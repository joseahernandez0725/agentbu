# Brief: AgentBu as a lean skeleton with tools (spec name: lean-base)

Written by the owner's architect (Team B) for Kiro, 18 Nov 2026. Kiro writes requirements.md, design.md and tasks.md from it,
checks every fact against the code, asks where it disagrees, and stops for review before building. Nothing here is code.
Team A owns `agentbu/backend/` in `coordinacion/ESTADO.md`; this brief is shared with Team A, who reviews the result before it
reaches `main`.

## Why this spec exists

The Kiroween category is **Skeleton Crew**: "a skeleton code template lean enough to be clear but flexible enough to support
various use cases. Show us its versatility with two distinct applications from your foundation." The owner's decision of
18 Nov: **what we deliver is the skeleton, AgentBu.** ContentBu and SupportBu are the two proofs that it works.

Today the base is a real skeleton in its wiring (the plugin protocol in `agentbu/plugin.py`, the `agentbu.apps` entry points,
K9 and the import guards), but it is not lean: it also holds tables and modules that only ContentBu uses. And it is missing
some tools that a second app will need. This spec makes the base **lean** (only what every app shares) and **useful** (the
shared tools a new app needs on day one), and gives Kiro two hooks that build an app and a business brand in minutes.

The test of success: a developer creates `apps/<name>/APP.md`, the hook builds a working app skeleton on AgentBu, and the
developer writes only what is specific to that app. SupportBu (next spec) is built exactly this way, and its build time is
measured and reported honestly.

## Part A: what leaves the base (ContentBu-only)

Read on 18 Nov from `agentbu/backend/agentbu/models.py` and the module list, with Team A's review; Kiro checks each item in
the code before moving it:
- **Leave the base:** the tables `Idea`, `IdeaCapture`, `ContentPost`, `OwnerEdit`, `AdvisoryFlag`; the modules `captions.py`,
  `postcheck.py`, `style/` (style packs, networks); and the idea and post functions of `repository.py` (about 900 lines today:
  splitting it is the largest piece of work).
- **Stay in the base, because they are skeleton tools every app can use:** every honesty check (`number_coverage`,
  `required_lines`, `non_empty_text`, `own_voice`, `length_limit`, the check registry and `rule_checker`), `Capture`,
  `CapturePhoto`, `Claim`, `DiscardedCounter`, the profile, tokens, limits and the Nebius call log.

They move to `apps/contentbu/backend/contentbu/`. Rules:
1. **No behaviour change for ContentBu.** Routes, responses, stored data and every existing test stay the same (backend 786,
   base suite, web, private-capture; compare the counts before and after, on this Windows computer the known environment
   failures are listed in `coordinacion/ESTADO.md`).
2. **Production must not break, and applied migrations are never rewritten.** Production (Neon) is at `0007` with these tables
   already created. `0001` to `0007` stay as the base's history, documented as "ContentBu's tables were born before the
   skeleton". Only the **code** of ContentBu's models moves to `apps/contentbu/`, on the same `Base` and metadata. **New** tables
   of each app go in that app's own Alembic branch (`version_locations` and `branch_labels`). Required checks: `alembic check`
   reports no pending change against a database at `0007`, and `upgrade head` on an empty database creates exactly what it
   creates today. No `DROP`, no `RENAME`, no `stamp` in production. Migration numbers are coordinated with Team A.
3. **Inventory first, then move.** The first task lists every class, function and test that moves, with where it goes and why,
   and stops for the owner's look before anything moves.
4. The guards get stronger, not weaker: the base still imports no app and names no app or industry, and the base's K9 fails if
   an app's model appears in the base again.

## Part B: what the base must offer every app (the tools)

What both apps need, and whether it exists today:

| Tool | ContentBu uses it to | SupportBu will use it to | Today |
|---|---|---|---|
| Business memory: profile, contact facts, industry | write in the owner's voice | answer with the business's public facts | exists |
| AI model client (Nebius) with daily cost cap, call log and a fake for tests | generate ideas and posts | talk to a customer | exists (`components/nebius.py`, `fakes.py`) |
| Honesty checks (number coverage, required lines, check registry) | check every post | check every answer | exists |
| **"Never a price" check**, a rule any app can turn on | (not used) | never quote a price | missing |
| **Public vs private** for business facts | never publish a private fact | never tell a customer a private fact | partial |
| **Owner hand-off**: an item for the owner to see and act on | post waiting for approval | a quote request to call back | only inside ContentBu |
| Tokens, rate limits, plugin registration | its routes | its routes, plus **public, rate-limited access** for customers | tokens exist; public access missing |
| Industries and demo businesses | style packs | trade topics | exists |

Rules from Team A's review for the two tools that face the public:
- **"Never a price" has two layers**, like every other safety rule here: code (amounts with `$`, "dollars"/"dólares", ranges,
  "from"/"desde", "per hour"/"por hora", in English and Spanish) and a model review as a backup. An answer that fails is never
  sent: it is replaced by a fixed sentence ("The owner will send you the quote" / "El dueño te enviará la cotización").
  Property test: no price-shaped text ever reaches the customer.
- **Public access** is the first route open to strangers, and it spends Nebius. It needs a limit per IP and per business, the
  existing daily Nebius cap, App Check on the page, no cookies, and nothing private in answers: only the profile's public
  `business_facts`. The owner hand-off never writes customer data to any log.
- **Judges' access code** (Team A's proposal, pending the owner's yes): without a code the apps run in a demo mode that spends
  no Nebius (ContentBu shows posts generated earlier for Demo Home Repairs, marked as such; SupportBu answers only with fixed
  sentences from the public profile); with the judges' code (given in the Devpost form, never in the repository; only its hash
  in production, in Secret Manager) generation and chat run live, with their own daily budget on top of the Nebius cap.

The spec designs the missing four as **generic tools in the base**, small and documented, each with tests (property tests where
the rule is a safety rule: "never a price" and "a private fact never reaches a public answer"). It does not build SupportBu.

## Part C: the "new app" hook

Twin of the existing `new-industry` hook. Creating `apps/<name>/APP.md` (a short description: what the app does, who talks to it,
which tools it uses) makes Kiro build:
- the app's backend package with its plugin registered under `agentbu.apps`, one health route, its own migration branch, and
  tests that prove the plugin loads and the guards pass;
- a README section and a steering note;
- nothing that names another app.
**ContentBu must end up as if it had been born from the skeleton** ("two distinct applications from your foundation"): after
Part A it has the same layout and registration the hook generates, and uses only the base's public tools (no private imports,
no special access). A test checks that every app under `apps/` has the shape the hook produces, so ContentBu and SupportBu are
provably built the same way. The write-up says honestly that ContentBu came first and the skeleton was extracted from it.
The hook is verified by creating a throwaway app in a test run and deleting it.
The startup site (`deploy/sites/agentbu/`, English and Spanish) then presents AgentBu as what it is: a skeleton for building
agents on one business, with a short "build your agent on AgentBu" section that links to the developer guide. Remove "and, soon,
its money" from the spine's caption: business-data is not planned before 4 Dec. Its steering file explains, in plain steps,
how a developer builds an agent on AgentBu (this becomes the base README's developer guide).

## Part D: a brand per business, from its logo (owner's decision, 18 Nov)

The owner chose this over an upload screen: **a Kiro hook, at build time.**
- Putting a logo in a business's folder (`.../businesses/<business>/brand/logo.svg` or `.png`) makes Kiro extract its main colours
  with a dev script (no new runtime dependency; the skeleton-theme spec already renders with the browser that Playwright finds),
  choose an accent that passes the contrast rules of the skeleton theme (adjusting lightness when the logo's colour fails, and
  saying so), and write `brand.json` next to the logo.
- The PWA uses, in order: the business's brand, then the industry's `theme.json` (skeleton-theme spec), then the default green.
  How the PWA learns which brand applies (for example a field in `GET /app`) is decided in the design; the base may change for
  this, since this spec owns the base.
- **Privacy and trademarks:** Master of the Fixes is not a public demo. Its real logo and brand stay in
  `apps/contentbu/backend/.local/` (git-ignored), never in the repository. Demo businesses get invented, hand-made logos.
- The visual kit (tokens, logo component, empty/loading/error states) should be usable by a second app's UI, not only by
  ContentBu's PWA. Propose where it lives.

## Out of scope
- SupportBu itself (next spec, built with the Part C hook).
- Business-data (transactions); it is off the critical path until after 4 Dec.
- New ContentBu features. Deployment (Team A releases).

## Constraints
- Kiro writes the code; the architect wrote this brief and reviews; Team A reviews before `main`.
- Branch: a new branch `esqueleto`, created from `main` after `diseno` has been merged into `main` and released by Team A (the
  owner creates it). `main` stays the meeting point.
- **Priority inside this spec** (19 to 21 Nov is three days for five things): (a) what SupportBu needs: "never a price", public
  access with limits, the owner hand-off; (b) the "new app" hook; **checkpoint**; (c) move ContentBu's code out of the base;
  (d) ContentBu with the hook's shape and the all-apps test; (e) the brand from the logo, last and the first thing to cut.
- Reserve half a day of Kiro before 25 Nov for hybrid-capture tasks 10 and 11 (README and hand-over) and the separate
  repository for #BuildHybridAI.
- Never read `.env`. No cloud commands. Ports 8001, 5174, 5175 and 5191 are the owner's; use 8101 and 5192 and stop only what
  you started. Windows computer: `.venv/Scripts/`, `npm.cmd`/`npx.cmd`.
- Code, comments and docs in English; owner-facing strings in English and Spanish.
- Time: 19 to 21 Nov. Checkpoints: after the shared tools and the hook (priority a and b), and after the inventory of what moves
  (before c). If time runs short, cut Part D first; never cut the move's safety (Part A rules 1 and 2), the tools SupportBu
  needs, or the hook.

## Questions Kiro should answer in the spec
1. Which migration approach lets each app own its tables without touching production's existing ones, and how is it tested?
2. What else in the base is used by only one app, beyond the list above?
3. What is the smallest public-access design for customers that keeps rate limits and never exposes owner tokens?
4. Where should the shared visual kit live so a second app can use it without copying files?
