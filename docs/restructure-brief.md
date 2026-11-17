# Brief: AgentBu base and two apps (spec name: restructure)

Written by the owner's architect for Kiro. Kiro writes requirements.md and design.md first and stops for review;
tasks.md and the move come after approval.

## Why

The product is now presented as **AgentBu**: a base for agents that know a small business and never invent or leak
anything, with two apps on top:

- **ContentBu** (exists): turns what the owner researches and photographs into posts for the public.
- **SupportBu** (next spec): talks to one prospective customer, gathers what the owner needs to prepare a quote, and
  hands it to the owner. It never gives prices.

Today the repository tells a different story. The base's Python package is called `contentbu`, the base lives in
`skeleton/`, and the two folders under `apps/` are industries (`professional-services`, `construction`), not apps. A
reader who opens the repository should see one base and two separate application folders. The hackathon rules require
"2 separate repo folders for the 2 separate applications".

## Target layout (Kiro refines it in design.md)

```
agentbu/                 the base (today's skeleton/)
  backend/               Python package `agentbu`: models, auth and tokens, rate limits, checks and the honesty
                         validator, style-pack loader, profiles and business facts, media, logging redaction
  industries/            what a business in each industry has, shared by both apps (rule data fields, languages,
                         trade terms, required lines, example businesses)
apps/
  contentbu/             app 1: its backend module (captures, ideas, posts, publishing, MCP connector), its PWA
                         (today's skeleton/web), its private-capture module, and its prompts per industry
  supportbu/             app 2: empty placeholder with a README until the next spec
.kiro/                   specs, steering, hooks, agents (stays at the root)
```

## Decisions already made

- **No behaviour change.** Same routes, same database schema, same responses. Every existing test passes, with the same
  count or an explained difference.
- **Rename only what a reader sees:** the base package `contentbu` becomes `agentbu`; `skeleton/` becomes `agentbu/`;
  `CONTENTBU_APPS_DIR` becomes `AGENTBU_INDUSTRIES_DIR` (or similar), still accepting the old name for now.
- **Keep, on purpose:** the `cbt_` token format (existing tokens must keep working), the database names, the browser
  storage keys `contentbu.*` (they belong to the ContentBu app), the MCP server name "ContentBu" (it belongs to the app),
  the ports, and every route path.
- **The base never imports an app.** Add a test that fails if anything under `agentbu/` imports from `apps/`.
- **The base names no industry** (keep K9, pointed at `agentbu/`) **and no app** (a new test: no "ContentBu" or
  "SupportBu" inside the base).
- **One server.** The deployment still runs one backend process; each app registers its routes on it. Splitting into
  services is not wanted.
- **The private-capture module stays copyable on its own** (it is copied into a separate repository later).
- **Specs already written are history.** Do not rewrite `.kiro/specs/*` from before this change; add a short note at the
  top of each saying the paths moved and pointing to this spec. Update steering, hooks, agents, scripts and the
  deployment spec to the new paths.
- **Git history:** move files with `git mv` so history follows them.

## What design.md must contain

1. A table mapping every current top-level path and every module of today's `contentbu` package to its new place, with
   the reason (base or ContentBu) for each module. Where a module mixes both, say how it is split, or why it stays whole.
2. How each app registers its routes and its pieces (pack prompts, checks) on the base.
3. How industries are shared: what stays in `agentbu/industries/<industry>/` and what moves to
   `apps/contentbu/industries/<industry>/` (today's prompts are ContentBu prompts).
4. Every place outside the code that names a path (Alembic config, pyproject, test configuration, Vite config, hooks,
   steering, agents, scripts, README files, the deployment spec, `.gitignore`) and how it changes.
5. Risks and how the move is checked (full suites, a fresh clone install, the K9 and import tests).

## Constraints

- Ports 8001, 5174, 5175 and 5191 belong to the owner. Use your own and stop only what you started.
- Never read `.env`.
- Git-ignored `.local/` folders move with their parent; say where each ends up.
