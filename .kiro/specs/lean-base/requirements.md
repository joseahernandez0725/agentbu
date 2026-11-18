# Requirements Document

## Introduction

The **lean-base** spec turns AgentBu into what the Kiroween category *Skeleton Crew* asks for: "a skeleton code template lean
enough to be clear but flexible enough to support various use cases", shown with two distinct applications built on it. What we
deliver is the skeleton. ContentBu and SupportBu are the two proofs that it works.

Today the base is a real skeleton in its wiring (the plugin protocol, the `agentbu.apps` entry points, K9 and the import guards)
but it is not lean (it holds tables and modules only ContentBu uses) and it lacks tools a second app needs on day one. The spec
works in the brief's priority order. Each letter is a stop of the plan:

- **(a) The tools SupportBu needs** (Requirements 1 to 5): a "never a price" check, public versus private facts, the owner
  hand-off, and public access with limits. The judges' access code is designed but **pending the owner's decision**.
- **(b) The "new app" hook** (Requirements 6 and 7), the twin of the `new-industry` hook, and the startup site as a skeleton.
- **Checkpoint 1**, then **(c) move ContentBu's code out of the base** (Requirements 8 to 11): inventory first, then the move
  with no change for ContentBu and no change to production's database.
- **(d) ContentBu with the hook's shape** and the all-apps test (Requirement 12).
- **(e) A brand per business from its logo**, and the shared visual kit (Requirements 13 and 14). Last, and the first to cut.

Source: `docs/lean-base-brief.md` (the owner's architect, Team B, 18 Nov 2026), the steering files `product.md`, `tech.md`,
`structure.md`, `testing.md`, `privacy.md` and `new-industry.md`, and the code. Style follows the `skeleton-theme` spec. The facts
the spec relies on were read from the repository (branch `esqueleto`, commit `4e29b1e`) and are listed in `design.md` ("Facts
checked"). **Where the code disagrees with the brief, or makes something harder than it assumes, the point is in Questions at the
end of this file** (the brief's four questions are Questions 1 to 4). The requirements follow the brief; where a question is open,
the text says which assumption it uses. Nothing is built before the owner's review of these three files.

## Out of Scope

- **SupportBu itself** (next spec, built with the Requirement 6 hook). This spec builds the tools and measures nothing about it.
- **Business-data** (transactions). It is off the critical path until after 4 Dec.
- **New ContentBu features.** ContentBu changes only where its code moves or its registration takes the hook's shape.
- **Deployment.** Team A releases. Files under `deploy/` and `firebase.json` are not edited here; what they would need is a
  question (Questions 5 and 6) or a handover note, never a change.
- **Rewriting an applied migration**, and any `DROP`, `RENAME` or `stamp` on production.
- **AI-generated images or video**, and publishing to a network (unchanged product rules).
- A new runtime dependency for the brand work (Requirement 13). Dependencies for the tools are Question 8.
- Hybrid-capture tasks 10 and 11 and the separate repository for #BuildHybridAI: half a day of Kiro is reserved for them
  before 25 Nov, outside this spec.

## Glossary

- **Skeleton**: the base, `agentbu/` (Python package `agentbu`, `agentbu/backend/`), plus its shared industries data. It imports
  no app and names no app or industry (K9).
- **App**: a Python package under `apps/<name>/backend/` that registers a plugin in the entry-point group `agentbu.apps`.
- **Tool**: a generic, documented, tested piece of the base that any app can use (Requirements 1 to 4).
- **Moved_Code**: the classes, functions and tests that Requirement 9 moves out of the base. **Inventory**: the list of
  Moved_Code with the place and the reason of each item (Requirement 8).
- **Price_Shaped_Text**: text that states or implies a price: an amount with a currency sign or word (`$`, "dollars",
  "dólares", "USD"), a range of amounts, "from"/"desde" before an amount, "per hour"/"por hora", in English and Spanish.
- **Fixed_Sentence**: the sentence sent in place of a refused answer: "The owner will send you the quote" / "El dueño te enviará
  la cotización".
- **Public_Facts**: the part of a business's profile that may be said to a stranger: its name, its `business_facts` (phone,
  website, email) and its `public_info` (services, hours and areas, written by the owner for the public; owner's answer to
  Question 9), and nothing else. **Private_Value**: any other text stored in the profile (`description` stays private unless the
  owner marks it public).
- **Handoff**: an item the owner sees and acts on, created by an app (a quote request to call back, a post waiting for approval).
- **Public_Route**: a route open to strangers (no owner token), under `/api/public/`.
- **Judges_Code**: a secret that switches an app from demo mode (no Nebius spend) to live mode. Its design is pending (Requirement 5).
- **App_Manifest**: `apps/<name>/APP.md`, a short description of what the app does, who talks to it and which tools it uses.
- **App_Shape**: the layout and registration the new-app hook produces (Requirement 6.3). The all-apps test checks it.
- **Base_Chain**: the Alembic revisions `0001` to `0007` and the ones the base adds after them. **App_Branch**: an app's own
  Alembic branch (`branch_labels`, its own `versions` folder) for tables the app adds after this spec.
- **Production_Head**: `0007`, the revision of the production database (Neon).
- **Brand**: `brand.json` next to a business's logo: its colours and the accent chosen from them. **Visual_Kit**: tokens, the logo
  component and the empty, loading and error states a second app's UI can use.
- **Checkpoint 1**: the stop after priorities (a) and (b). **Checkpoint 2**: the stop after the Inventory, before anything moves.

## Requirements

### Requirement 1: A "never a price" check any app can turn on (priority a)

**User Story:** As the owner of a business that quotes jobs, I want my assistant to be unable to state a price to a customer, so
that I am never held to a number I did not give.

#### Acceptance Criteria

1. THE base SHALL offer a check with slug `never_a_price`, registered in the check registry like the existing checks, that an
   app turns on by declaring its slug. An app that does not declare it is unaffected (ContentBu declares nothing new).
2. THE first layer SHALL be code: a pure function `find_prices(text)` that returns every Price_Shaped_Text it finds, in English and
   Spanish: amounts with `$`, `US$`, `USD`, "dollars", "bucks", "dólares", "pesos"; amounts with thousands separators of either
   language (`1,200`, `1.200`, `1 200`); ranges (`50-80`, "between 50 and 80", "entre 50 y 80"); "from"/"desde" before an amount;
   "per hour"/"por hora", "per square foot", "/hr"; and spelled-out amounts next to a currency word ("fifty dollars", "cincuenta
   dólares"). The word list lives in one table in one module.
3. THE second layer SHALL be a model review: after the code layer passes, a review call asks the fast model whether the answer
   states or implies a price. The review is a backup and never the only layer: an answer the code layer refuses is refused whether
   or not the review ran.
4. AN answer that fails either layer SHALL NEVER be sent. It SHALL be replaced by the Fixed_Sentence in the language of the
   conversation. The replacement SHALL happen in one function, `guard_answer(...)`, that every app calls; no app writes its own.
5. WHEN the review call itself fails (a Nebius error, the daily cap), `guard_answer` SHALL fail closed: the Fixed_Sentence is sent,
   never the unreviewed answer. In demo mode (Requirement 5) the review does not run; the answers are fixed sentences already, and
   the code layer still runs on them.
6. A **property test** SHALL generate Price_Shaped_Text in both languages (amount formats, currency words and signs, ranges,
   "from"/"per hour" forms, surrounding words, upper and lower case, accents with and without) and assert that no output of
   `guard_answer` contains a match of `find_prices`, with the review stubbed to "no price" (so only the code layer is under test).
   A second property SHALL assert that texts with no amount and no price word pass the code layer unchanged.
7. THE false-positive policy SHALL be tested with examples: phone numbers, street numbers, years, opening hours ("from 9 to 5",
   "de 9 a 5") and counts ("3 bedrooms") are **not** prices. The policy is Question 10.
8. THE check SHALL ignore the network of the check signature (Question 7), and the Fixed_Sentences SHALL exist in both languages
   as owner-facing strings.

### Requirement 2: Public versus private facts (priority a)

**User Story:** As the owner, I want a clear line between what a customer may be told about my business and what stays mine, so
that a private fact never leaves.

#### Acceptance Criteria

1. THE base SHALL offer one function, `public_facts(profile)`, that returns Public_Facts as an **allowlist projection**: the name,
   the `business_facts` that are set and the `public_info` (lists of `services`, `hours` and `areas`). Every other profile field
   (`description`, `audience`, `topics`, `trusted_sources`, `voice_samples`, `hard_rules`, `rule_data`, `timezone`) is a
   Private_Value. Adding a field to the profile SHALL NOT add it to the projection.
2. EVERY app that answers a stranger SHALL build the model's context from `public_facts` only. The base SHALL offer
   `public_context(profile)` (the text an answer may be written from) so no app builds its own.
3. THE base SHALL offer a check with slug `no_private_facts` and a function `leaked_private_values(text, profile)`. A text fails
   when it contains a Private_Value of at least 4 characters, compared case- and accent-insensitively, **unless** the same text is
   also a Public_Fact (a phone that is in both is public). The check reads the values from the check context (a new optional field).
4. `guard_answer` SHALL run this check together with `never_a_price` and answer with the Fixed_Sentence for a leak too. A leak is
   never described in the sentence.
5. A **property test** SHALL generate a profile with arbitrary Private_Values and arbitrary Public_Facts and assert: (a) the
   output of `public_context` contains no Private_Value that is not also public; (b) an answer that contains a Private_Value never
   leaves `guard_answer`.
6. THE profile SHALL get one new stored field, `public_info`, in the same base revision as the other new tables (`0008`): a JSON
   object with the optional lists `services`, `hours` and `areas` (each item one line of text, bounded in count and length, no
   unknown key). It defaults to empty. It is part of the profile's API shape, so: the profile's response carries it; the profile's
   **update** treats an absent `public_info` as "leave it unchanged" (so a client that does not know the field, such as the ContentBu
   PWA, never erases it); the seed reads it from `profile.json`. This is the one deliberate, additive change to ContentBu's profile
   response in this spec; the snapshot is updated in the same commit if it moves.

### Requirement 3: The owner hand-off (priority a)

**User Story:** As the owner, I want anything an app cannot or should not decide on its own to wait for me as an item I can see and
act on, so that nothing gets lost and nothing is decided in my name.

#### Acceptance Criteria

1. THE base SHALL offer a table `owner_handoffs` and a business-scoped repository `HandoffRepository` with `create`, `get`, `list`
   (optionally by status) and `set_status`. A Handoff has an id, a business, the name of the app that made it, a `kind` (free text
   chosen by the app), a short `summary` for the owner, `details` (JSON), a status (`open`, `seen`, `done`) and timestamps. Statuses
   move `open → seen → done`, or `open → done`; any other change is refused.
2. A Handoff of another business SHALL answer "not found" exactly like an unknown id (the same rule as every repository).
3. THE repository SHALL write **nothing about the customer to any log**: no `details`, no `summary`, no contact. Its `repr` shows
   ids only. A test SHALL create a Handoff with a distinctive string in `details`, fail it on purpose, and assert that the string
   is in no captured log record, in no exception text and in no `repr`.
4. THE table SHALL be added by a new revision on the Base_Chain (`0008`, additive, no change to an existing table) and SHALL be in
   the base's metadata. Its design lets a later revision purge old items (Question 11).
5. THE base SHALL NOT add routes for Handoffs. An app exposes them behind its own authentication. ContentBu does not use the
   Handoff in this spec (Question 12): Requirement 9 forbids a behaviour change.
6. A **property test** SHALL assert business isolation: for any two businesses, nothing created for one is listed or read by the
   other.

### Requirement 4: Public access with limits (priority a)

**User Story:** As the owner of a business, I want a customer who is not logged in to talk to my assistant, with limits that stop
a stranger from spending my AI budget, and with nothing of mine exposed.

#### Acceptance Criteria

1. THE base SHALL offer the building blocks of a Public_Route, not a SupportBu route: a router factory `public_router(...)` that
   mounts under `/api/public/businesses/{business_id}`, a dependency that admits only a business **declared public** by the
   deployment (a setting listing business ids, like the demo businesses; an undeclared id answers 404, the same as an unknown id),
   and the gates below.
2. EVERY Public_Route SHALL be rate limited **per IP and per business**, with a sliding hour kept in the database (so that several
   Cloud Run instances share the count). A rejected call answers 429 with `Retry-After` and the existing error body. The IP is
   stored only as a keyed hash (Question 5), never as text; no table, log or error body holds an address.
3. EVERY Public_Route that spends Nebius SHALL go through the existing daily cost cap, and SHALL be able to use a **separate cap**
   for public spend so that strangers cannot use up the owner's own budget (Question 13).
4. A Public_Route SHALL require an **App Check** token in a header, verified on the server. The gate is a protocol with a real
   implementation and a fake for tests; with no gate configured **in production** the routes are closed (fail closed). The real
   verifier (Question 8, accepted) uses PyJWT with `cryptography`: Firebase's public keys from
   `https://firebaseappcheck.googleapis.com/v1/jwks`, cached for at most 6 hours, RS256 and type JWT only, `iss` equal to
   `https://firebaseappcheck.googleapis.com/<FIREBASE_PROJECT_NUMBER>`, `aud` containing `projects/<FIREBASE_PROJECT_NUMBER>`, `exp`
   in the future. Keys that cannot be fetched close the route (503); a bad token is a 401. No test calls the network.
5. A Public_Route SHALL set **no cookie** and read none. A test asserts that no response has `Set-Cookie`.
6. A Public_Route SHALL return only explicit allowlist response models. No owner token, no token hash, no business id other than
   the one in the path, no Private_Value, no profile field outside Public_Facts. A test walks the OpenAPI schema of every
   Public_Route and fails on a field name that looks like a token or a secret, and a second test sends a valid owner token to a
   Public_Route and asserts that it makes no difference.
7. THE owner's tokens SHALL never be accepted, hinted at or mentioned by a Public_Route: a bad request answers with the same
   generic bodies as every route, and the error contract of the base (`code` field) is unchanged.
8. THE access log SHALL keep logging method, redacted path, status and duration only. A customer's message is never written to
   any log, and the redaction of Handoff data holds on these routes (Requirement 3.3).
9. THE public gates (limit, App Check, declared business, no cookie) SHALL be one dependency list applied by `public_router`, so an
   app cannot mount a Public_Route without them.
10. The **smallest design** that satisfies this requirement is Question 3's answer in `design.md`.

### Requirement 5: Judges' access code (priority a, **approved by the owner: Question 14 is YES**)

**User Story:** As a judge, I want to try the apps live without the project paying for strangers' traffic, so that the demo is
safe to leave online.

*Status: Team A's proposal, approved by the owner on 19 Nov (see "Answers from the owner" in `tasks.md`). Built in task 6, after
task 5. The code itself is never in the repository; only its hash is read, from settings.*

#### Acceptance Criteria

1. WITHOUT a code the apps SHALL run in **demo mode** and spend no Nebius: ContentBu shows posts generated earlier for Demo Home
   Repairs, marked as such; SupportBu answers only with fixed sentences from the public profile.
2. WITH the Judges_Code, generation and chat SHALL run live, under their **own daily budget on top of** the Nebius cap.
3. THE code SHALL be given in the Devpost form and SHALL never be in the repository. Production SHALL hold **only its hash**, in
   Secret Manager. The comparison SHALL be constant time, the code SHALL be redacted from every log, and wrong guesses SHALL count
   against the per-IP limit of Requirement 4.
4. THE base SHALL offer the mode as one function, `resolve_mode(request) -> "demo" | "live"`, so apps do not each invent it.
5. ContentBu's demo mode changes ContentBu's behaviour, so it is kept **minimal** (owner's answer): for a business the deployment
   declares as a demo business, a generation request without the code returns a post generated earlier for that business,
   clearly marked as such, and spends no Nebius; with the code it runs live. Every other business, and every request that is not a
   generation for a declared demo business, behaves exactly as before. It is built in task 6, before the move, and its tests move
   with the code.

### Requirement 6: The "new app" hook (priority b)

**User Story:** As a developer, I want to create `apps/<name>/APP.md` and get a working app skeleton on AgentBu, so that I write
only what is specific to my app.

#### Acceptance Criteria

1. A Kiro hook `.kiro/hooks/new-app.json` SHALL fire when `apps/<name>/APP.md` is created (`PostFileCreate`, matcher
   `apps/[^/]+/APP\.md$`), like `new-industry.json`, and a steering file `.kiro/steering/new-app.md` SHALL hold the recipe that the
   hook and any chat follow. The recipe carries the stop conditions of `new-industry.md`: a name that is not lower-case letters,
   digits and hyphens, an existing app folder, or a name already used by an installed plugin stops the hook and asks.
2. THE input SHALL be `APP.md`, a short plain description: what the app does, who talks to it, which tools it uses. It is the
   only source of the app's facts.
3. THE hook SHALL build **exactly** this (the App_Shape): `apps/<name>/backend/pyproject.toml` with the entry point
   `agentbu.apps`; the package `<name>/` with `plugin.py` (a plugin with a `name`, `register` and `lifespan`), one health route
   `GET /api/<name>/health` that answers `{"app": "<name>", "ok": true}` and needs no database, and a `migrations/versions/`
   folder for the app's future Alembic branch; `tests/` with a test that the plugin loads through the entry point and the guards
   pass; a section for the app in the README and a steering note `.kiro/steering/<name>.md`.
4. THE hook SHALL change **no code** of `agentbu/backend/` and no other app. It SHALL name no other app in anything it writes.
   If the app would need a base change, it stops and says what is missing (the same rule as `new-industry`).
5. THE app's package SHALL import only the base's public tools (Requirement 12.3).
6. A verification script `.kiro/scripts/verify_app.py <name>` SHALL check the App_Shape of an app folder and be what the hook runs
   last. The hook is verified by a test run that creates a **throwaway app**, runs the script and the app's tests, and deletes
   the folder (and only that folder).
7. THE recipe SHALL work on this Windows machine: paths with `.venv/Scripts/`, and the hook's command lines written for it as
   well as for Linux (the existing hook prompt names `.venv/bin/python`).
9. IN the same task, THE `new-industry` hook's prompt SHALL be fixed to name the Windows interpreter path (`.venv/Scripts/python`)
   as well as `.venv/bin/python` (owner's answer to Question 20). Nothing else in that hook or in its steering file changes.
8. THE time from creating `APP.md` to a passing skeleton SHALL be **measured** in the throwaway run and recorded in
   `docs/kiro-log.md` as it was, not rounded.

### Requirement 7: A developer guide and the startup site as a skeleton (priority b)

**User Story:** As a developer who finds AgentBu, I want a plain guide to build an agent on it, so that I can start in minutes.

#### Acceptance Criteria

1. A steering file (`new-app.md`, Requirement 6) SHALL explain in plain steps how a developer builds an agent on AgentBu. It
   becomes the base README's developer guide (the base README links to it, or the text is copied; one source of truth is kept).
2. THE startup site `deploy/sites/agentbu/` (English `index.html`, Spanish `es/index.html`) SHALL present AgentBu as what it is: a
   skeleton for building agents on one business, with a short **"Build your agent on AgentBu"** section that links to the guide.
3. THE spine's caption "and, soon, its money" (`index.html`, "The spine is the memory of one business: its profile and, soon, its
   money.") and its Spanish counterpart SHALL be removed: business-data is not planned before 4 Dec.
4. THE site SHALL keep the rules of the `skeleton-theme` spec (the same tokens, no script, no external request, no claim that is not
   true today, no numbers or customers). The write-up SHALL say honestly that ContentBu came first and the skeleton was extracted
   from it.
5. *Assumption (Question 6):* `deploy/sites/` is Team A's area for deploy files but the previous spec changed it. This spec changes
   only `deploy/sites/agentbu/` (and `es/`), nothing else in `deploy/`.

### Requirement 8: The Inventory first, then a stop (priority c, Checkpoint 2)

**User Story:** As the owner, I want to see exactly what will move and why before anything moves.

#### Acceptance Criteria

1. THE first task of Part (c) SHALL write `docs/lean-base-inventory.md`: every class, function, module, schema and **test** that
   moves, with where it goes (`apps/contentbu/backend/contentbu/...`) and why, and every item that stays and why. It starts from
   the lists in `design.md` ("What moves") and corrects them against the code.
2. THE Inventory SHALL record the **baseline**: the test counts of the four suites (base, ContentBu backend, web, private-capture)
   and the known environment failures on this computer (`test_d7` path separator, `test_private_capture_standalone` symlinks, the
   private-capture H5 and H6 property tests timeouts), and the OpenAPI snapshot hash of ContentBu.
3. THE Inventory SHALL state, for each table that moves, what happens to a table that stays and refers to it (Question 15:
   `claims` refers to `content_posts`).
4. THE plan SHALL **stop** after the Inventory for the owner's look. Nothing moves before the owner answers.

### Requirement 9: Move ContentBu's code out of the base with no change for ContentBu (priority c)

**User Story:** As the owner, I want the base to hold only what every app shares, and ContentBu to work exactly as before.

#### Acceptance Criteria

1. THE code of the Moved_Code (the models `Idea`, `IdeaCapture`, `ContentPost`, `OwnerEdit`, `AdvisoryFlag` and, as Question 15
   explains, `Claim`; the modules `captions.py` and `postcheck.py`; the idea and post part of `repository.py`; the ContentBu-only
   schemas; the matching tests) SHALL move to `apps/contentbu/backend/contentbu/`, in small steps, each leaving the suites as green
   as the baseline.
2. THERE SHALL be **no behaviour change for ContentBu**: every route and every request and response shape (the snapshot in
   `apps/contentbu/backend/tests/data/baseline_snapshot.json` and `test_restructure_guards.py` stay as they are and pass), every
   stored value, and every existing test. The counts of the four suites SHALL be compared before and after and each difference
   explained (a test that moved with its code is moved, not lost).
3. THE moved models SHALL stay on the **same `Base` and metadata** (`agentbu.models.Base`), with the same table names, columns,
   constraints and indexes. The base keeps ownership of `Base` and of the naming convention.
4. THE repository SHALL be split so the base keeps the business, profile, capture, token-independent and Nebius-log functions, and
   ContentBu gets its own `IdeaPostRepository` (name decided in the Inventory) over the same session. A ContentBu route or service
   that used a moved function calls the new one. No function is copied twice.
5. THE parts that mix a staying table and a moving one (`list_posts_citing_capture`, `apply_capture_sources`, `get_capture_trust`
   and the `claims` relationship) SHALL be listed in the Inventory with their destination. None is left half in the base.
6. THE base SHALL name no app and no moved concept after the move (an idea, a post, a network, a caption). The base's
   `style/` keeps only what checks and industries need (`Industry`, `Network`, `CheckResult`, `CheckContext`, the loaders);
   the brief's "style packs" are already ContentBu's (`apps/contentbu/industries/`, `contentbu/pack.py`) and do not move.
7. THE **web** and **private-capture** suites SHALL not change.

### Requirement 10: Production's database is never touched (priority c)

**User Story:** As the owner, I want the move to be invisible to production.

#### Acceptance Criteria

1. THE revisions `0001` to `0007` SHALL stay exactly as they are (byte for byte; a test compares their hashes to the ones recorded
   in the Inventory) and be documented as "ContentBu's tables were born before the skeleton". No applied migration is rewritten.
2. ON a database at the Production_Head, `alembic check` run **in an environment where ContentBu is installed** SHALL report no
   pending change. The same command in a base-only environment is not a valid check (the base's metadata no longer holds
   ContentBu's tables; see `design.md`). The check SHALL be a test that builds a database at `0007` and runs the command.
3. `upgrade` to the head of the Base_Chain on an **empty** database SHALL create exactly what it creates today for `0001` to
   `0007`: a test compares the tables, columns, types, defaults, constraints, indexes and foreign keys read through the
   inspector before and after, with the only additions being the tables of `0008`.
4. THE new revision `0008` (Requirements 3 and 4) SHALL be additive and compatible with the previous revision, as the Alembic
   template demands. Revision numbers SHALL be coordinated with Team A before the file is created (Question 16).
5. THERE SHALL be no `DROP`, no `RENAME`, no `stamp` in any revision or in any command this spec runs against production. No cloud
   command is run.
6. **Each app's new tables** SHALL go in that app's own Alembic branch (`branch_labels`, its own `versions` folder, found through
   the app's entry point). The mechanism SHALL be built and tested with a throwaway app, and SHALL leave the head of the Base_Chain
   unchanged: while no app has a branch, `alembic upgrade head` keeps working as it does today. The command that must be used once
   a branch exists (`heads`, not `head`) and the release files it affects are handed to Team A (Question 5).
7. A test SHALL prove the branch mechanism: with the throwaway app's branch present, `upgrade heads` creates its table, a downgrade
   of that branch alone removes it, and no table of the Base_Chain is touched.

### Requirement 11: The guards get stronger (priority c)

**User Story:** As a reviewer, I want proof that the base stays lean.

#### Acceptance Criteria

1. THE existing guards SHALL keep passing unchanged in meaning: the base imports no app, names no app and names no industry
   (`test_agnostic_base.py`), and the ContentBu app code names no industry (`test_agnostic_app.py`).
2. A new base test SHALL list the tables of `Base.metadata` **in a base-only environment** and fail on any table not in the
   allowlist of the skeleton (businesses, business_profiles, discarded_counters, captures, capture_photos, nebius_call_logs,
   api_tokens, rate_events, the tables of `0008`, and `alembic_version`), so an app's model appearing in the base again fails
   the base's K9.
3. A new test SHALL fail when a module of the base imports a name that `design.md` lists as moved.
4. THE base suite SHALL keep running in a virtualenv with only `agentbu` installed.
5. THE all-apps test of Requirement 12 SHALL be part of the guards.

### Requirement 12: ContentBu with the hook's shape, and the all-apps test (priority d)

**User Story:** As a judge, I want proof that both apps are built the same way, from the same foundation.

#### Acceptance Criteria

1. AFTER the move, ContentBu SHALL have the App_Shape of Requirement 6.3 (the package layout, the `agentbu.apps` entry point, the
   plugin, a `migrations/versions/` folder, the tests that the plugin loads and the guards pass, a README section and a steering
   note). Its routes and paths do not change: the health route `GET /api/contentbu/health` is the one addition (Question 17), and
   the route snapshot is updated for it, in the same commit, as a deliberate and reviewed change.
2. A test SHALL check that **every app under `apps/`** has the App_Shape: ContentBu and the throwaway app of the hook test, and
   SupportBu once it exists. The test reads the apps from the folder, not from a list.
3. EVERY app SHALL use only the base's **public tools**: no import of a name whose module or name starts with an underscore, and
   no import from a module of the base outside the list the base declares public (Question 18). A test reads each app's syntax
   tree and fails on the others. No app has special access.
4. THE README and the write-up SHALL say honestly that ContentBu came first and the skeleton was extracted from it, and that the
   all-apps test proves the shape, not the history.

### Requirement 13: A brand per business, from its logo (priority e, the first thing to cut)

**User Story:** As the owner of a business, I want the app to take my logo's colours without an upload screen.

#### Acceptance Criteria

1. A Kiro hook `.kiro/hooks/new-brand.json` SHALL fire when a logo (`logo.svg` or `logo.png`) is created in
   `agentbu/industries/<industry>/businesses/<business>/brand/`. It runs a **dev script** (no new runtime dependency; the
   `skeleton-theme` spec already renders with the browser that Playwright finds) that extracts the logo's main colours, chooses an
   accent that passes the contrast rules of the skeleton theme (adjusting lightness when the logo's colour fails, and **saying
   so**), and writes `brand.json` next to the logo.
2. THE PWA SHALL use, in order: the business's brand, then the industry's `theme.json` (skeleton-theme spec), then the default
   green. How the PWA learns which brand applies is Question 19 (a business has no folder name in the database, so a field in
   `GET /app` alone cannot find it).
3. **Master of the Fixes is not a public demo.** Its real logo and brand stay in `apps/contentbu/backend/.local/` (git-ignored),
   never in the repository. Demo businesses get **invented, hand-made logos**. A test fails when a `brand/` folder of a business
   that is not a demo is tracked by git.
4. THE brand SHALL pass the contrast table of the skeleton theme (text 4.5:1, UI 3:1) by a test, and SHALL change no meaning
   colour (green passed, amber warning, red failed).
5. IF time runs short, THIS requirement is cut first. Nothing in Requirements 1 to 12 depends on it.

### Requirement 14: A visual kit a second app's UI can use (priority e)

**User Story:** As the developer of a second app's UI, I want the tokens, the logo and the states without copying files.

#### Acceptance Criteria

1. THE kit (tokens, logo component, empty, loading and error states) SHALL live in one place that both the ContentBu PWA and a
   second app's UI import. The place is Question 4's answer in `design.md`.
2. THE kit SHALL name no app and no industry, and the startup site's inline copy of the tokens ("a web test keeps them equal")
   SHALL be replaced by a test against the kit's single source.
3. THE ContentBu PWA SHALL look the same after the kit moves: its web suite passes unchanged and a screenshot check on the Idea
   Board matches at Phone_Size.

### Requirement 15: Boundaries and checks

**User Story:** As Team A, I want to review a change that stays inside its lanes.

#### Acceptance Criteria

1. THE work SHALL be on branch `esqueleto`. `agentbu/backend/` is Team A's: this spec owns the base for its duration, and Team A
   reviews the result before it reaches `main`. No push, no merge and no release is made by this spec.
2. NO `.env` SHALL be read. NO cloud command (`gcloud`, `firebase`, a deploy, a migration against Neon) SHALL be run.
3. PORTS 8001, 5174, 5175 and 5191 are the owner's. The spec uses **8101** (backend) and **5192** (Vite) only if needed, started
   with `control_pwsh_process`, and stops only what it started.
4. WINDOWS: virtualenvs are used as `.venv/Scripts/python`, and PowerShell commands use `npm.cmd` and `npx.cmd`. A command's output
   that is needed is redirected to a file under `.local/` and read with the file tools.
5. CODE, comments and docs SHALL be in English; every owner-facing string SHALL exist in English and Spanish, and the EN/ES strings
   hook passes on every save of a table.
6. AFTER each priority stop the plan SHALL report the counts of the four suites against the baseline of Requirement 8.2.
7. IF time runs short, the order of cuts is: Requirement 13 and 14 first; never the safety of the move (Requirements 9.2 and 10), the
   tools of Requirements 1 to 4, or the hook (Requirement 6).

## Questions

These are the brief's four questions (1 to 4) and the points where the code disagrees with the brief or makes something harder than
it assumes (5 onward). Each has a recommendation; the requirements use it until the owner answers. `design.md` ("Answers to the
brief's questions") has the long form of 1 to 4.

1. **Which migration approach lets each app own its tables without touching production's?** *Recommendation:* keep `0001` to `0007`
   as the Base_Chain; the moved models stay on the same `Base`; add `0008` for the base's own two new tables; give each app a
   `migrations/versions/` branch (own `branch_labels`) found through its entry point and run by a small wrapper, `agentbu.migrate`,
   because `alembic.ini` cannot list app folders without naming an app (K9 scans `.ini`). The head of the Base_Chain stays singular
   until an app has a revision. Tested with a database at `0007` and a throwaway app (Requirement 10).
2. **What else in the base is used by only one app?** Beyond the brief's list: the ContentBu-only response and request schemas in
   `schemas.py` (about half of its 569 lines: `IdeaOut`, `ContentPostOut`, `GeneratePostIn`, `EditPostIn`, `MarkPostedIn`,
   `NetworkOut`, `AppSetupOut`, ...), `MeOut` and `DemoBusinessOut`, the `Claim` model, `Network` publishing fields, the two
   token labels `mcp` and `extension` and the rate kinds `capture` and `generation` (a check constraint each), `source_type`
   `manual/mcp/extension` on captures, the photo settings in `AppLimits`, `origin.py` and `claims.py` (ContentBu's capture and
   claim rules), `components/fakes.py` (partly), and the idea/capture/generation purposes in `config.py`. The Inventory decides each
   (design.md, "What else is single-app"). Some cannot move without a migration and therefore stay (Question 15).
3. **What is the smallest public-access design?** See `design.md`: a declared-public business, no token, a per-IP and per-business
   database limit, App Check, no cookie, allowlist responses, a separate cap for public spend, and demo mode as the default if the
   Judges_Code is approved.
4. **Where does the shared visual kit live?** *Recommendation:* `agentbu/web-kit/` (CSS tokens, logo, React components), imported
   by a Vite alias, with no copy and no new package manager feature. See `design.md`.
5. **`deploy/` and the release scripts** (Team A's): `backend.Dockerfile` copies only `agentbu/backend/alembic`, `release.sh`
   runs `alembic upgrade head` and prints `alembic heads | head -1`, and `check_database.py` runs `upgrade head`. With an App_Branch
   they need `heads` and the wrapper. Nothing is needed until an app has a revision, so this spec **hands over a note** instead of
   editing them. Also the per-IP limit needs a secret for the IP hash (`PUBLIC_IP_HASH_KEY`) in Secret Manager, which is a deploy
   change. Is a note enough?
6. **Who owns `deploy/sites/`?** The brief says deployment belongs to Team A and the previous spec changed `deploy/sites/`. This
   spec assumes the startup site is in scope (Requirement 7), with Team A reviewing.
7. **The check signature has a `Network`.** `DeterministicCheck.check(post_text, claims, network)` and `RuleChecker.check` need a
   `Network`, which is a ContentBu idea (publishing fields). `never_a_price` and `no_private_facts` have no network, and SupportBu has
   none. *Recommendation:* keep the signature for the existing checks, and let the two new checks be pure functions
   (`find_prices`, `leaked_private_values`) used through `guard_answer`, with check classes registered for the registry that ignore
   the network. Changing the protocol to make `network` optional touches every existing check and test: not now.
8. **App Check needs a library the base does not have.** Verifying a Firebase App Check token needs a JWT library (PyJWT and
   `cryptography`). The base has no JWT dependency, and the product rules say "no new dependency" only for the web theme, but a
   new runtime dependency in the base is a change Team A should accept. Alternatives: verify in front of the service (Cloud
   Endpoints or the Firebase Hosting rewrite), or ship the gate as a protocol with a fake and leave the real verifier for the
   SupportBu spec. *Answer:* the protocol and the fake at Checkpoint 1; after it, Team A and the owner accepted PyJWT with
   `cryptography`, and the real verifier is built (task 5.4).
9. **Public notes.** Public_Facts today are only a name, a phone, a website and an email (there is deliberately no address). That
   is enough for "answer with the business's public facts" only for contact questions. Hours, services and areas need a public
   field. *Recommendation:* decide with SupportBu's spec; adding a `public_notes` list means a column on `business_profiles` and a
   change to `ProfileFields` and the OpenAPI snapshot. Not in this spec unless the owner says so. Is `description` public?
10. **The false-positive policy of "never a price".** "from 9 to 5" and "desde las 9" look like "from"/"desde" before an amount.
    *Recommendation:* treat "from"/"desde" as a price word only with a currency sign, a currency word or a price unit nearby, and
    treat a bare number after it as a time. The cost of a false positive is a Fixed_Sentence, never a leaked price. Does the owner
    prefer to over-refuse?
11. **Retention of customer data.** Handoffs hold what a customer typed. The brief says nothing about how long. *Recommendation:*
    no deletion code now; `0008` includes `created_at` and the repository's `delete`, so a retention rule is a one-line job later.
12. **The brief's table says ContentBu uses the Handoff ("post waiting for approval").** Rule 1 says no behaviour change. This spec
    keeps ContentBu's status machine and does not use the Handoff there.
13. **One daily cap for everyone.** `NEBIUS_DAILY_COST_CAP_USD` sums the cost of every business for the UTC day. Public traffic and the
    owner's own generation would share it, and a stranger could use it up. *Recommendation:* a second cap summed over the calls
    whose `purpose` starts with `public_` (the call log has `purpose` already), checked by the same client.
14. **Judges' access code (Team A's proposal): pending the owner's yes.** If yes: Requirement 5 is built, and ContentBu's demo mode is a
    behaviour change that needs its own decision (Requirement 5.5). If no: public access must carry live spend for strangers, which
    makes the separate cap (Question 13) and App Check (Question 8) mandatory before SupportBu goes online.
15. **`Claim` cannot stay in the base.** The brief keeps `Claim` and moves `ContentPost`, but `claims.content_post_id` is a foreign
    key to `content_posts` and `Claim.content_post` is a relationship to `ContentPost`. Without `ContentPost` in the same metadata
    SQLAlchemy cannot build the mapper or the tables. Dropping the foreign key is a migration and the brief forbids touching
    production's tables. *Recommendation:* `Claim` moves with `ContentPost`. Consequence: the claim helper functions and
    `RetainedClaim` (used by every check) stay where checks need them. The brief's "honesty checks stay" is not affected.
16. **Migration numbering and the Team A coordination file.** `coordinacion/ESTADO.md` is outside this repository and was not read.
    The numbers `0008` and the branch labels are proposed here; Team A must confirm they are free before the revision is written.
17. **A health route for ContentBu.** The hook's shape has one health route; ContentBu has none today (no route named health in
    the base or in ContentBu). Adding it changes the route snapshot. *Recommendation:* yes, one route, no database, reviewed once.
18. **What is a "public tool" of the base?** The brief says ContentBu uses only the base's public tools with no private imports.
    Today ContentBu imports 26 base modules (`agentbu.repository`, `agentbu.schemas`, `agentbu.origin`, `agentbu.checks`, ...) and
    none is declared public. *Recommendation:* a short list in `agentbu/__init__.py` (`PUBLIC_MODULES`) of the modules apps may
    import, and the all-apps test reads it. `agentbu.models` stays public because `Base` is needed by moved models.
19. **How the PWA learns the brand.** A business's folder name is not stored (the database holds only `style_pack` and the profile),
    and the production image removes every `businesses/` folder. *Recommendation:* the seed writes `brand` into a new nullable JSON
    column of `business_profiles` (additive, `0009`), and `GET /app` returns it; the logo file is served from the PWA's static
    assets by a build step. Cut with Requirement 13 if time runs short.
20. **The hook on this machine.** The `new-industry` hook prompt runs `.venv/bin/python`, which does not exist on Windows. The new
    hooks give both forms. Should the old hook be fixed too (a change outside this spec)?
21. **`plugin_limits` uses only the first plugin's limits.** With ContentBu and SupportBu installed, only the first by name gets its
    `build_limits()` read; the other's limits object is ignored. The public settings therefore live in the base `AppLimits`. Should
    the base merge the limits of every app (a change to `plugin.py`)? *Answer (Team A, after Checkpoint 1):* yes, now. The base
    combines the limits of every installed app into one object that is an instance of each app's class; a shared limit set to
    different values by two apps stops the start (task 5.5).
