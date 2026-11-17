# Repository structure

## One base, two apps, shared industries

The product is presented as **AgentBu**: a base for agents that know a small business and never invent or leak anything,
with two apps on top. Source of the change: `docs/restructure-brief.md`; the spec is `.kiro/specs/restructure/`.

| Part | Where | What it holds |
|---|---|---|
| **Base** | `agentbu/` | Python package `agentbu` (`agentbu/backend/`): models, repository, schemas, auth and tokens, rate limits, checks and the honesty validator, industry loader, profiles and business facts, media, log redaction, the FastAPI factory and the plugin protocol. It imports no app and names no app or industry. |
| **Industries** (shared) | `agentbu/industries/<industry>/` | `industry.py` (rule data fields, required lines, languages, trade terms), `businesses/<business>/profile.json`, README, `INDUSTRY.md` for a new one |
| **App 1: ContentBu** | `apps/contentbu/` | `backend/` (package `contentbu`: captures, ideas, posts, publishing, MCP connector), `web/` (the PWA), `private-capture/` (copyable on its own), `industries/<industry>/` (its prompts and pack), `scripts/` (end-to-end checks) |
| **App 2: SupportBu** | `apps/supportbu/` | A placeholder README until its spec. It will talk to one prospective customer, gather what the owner needs for a quote, and never give prices. |

A **business** is data inside an industry: `agentbu/industries/<industry>/businesses/<business>/profile.json` (name,
voice samples, audience, topics, trusted sources, rule data such as a license number and state). It points to its
industry through `businesses.style_pack`, which holds the industry slug (`professional-services`, `construction`).
Rules live at both levels: the industry defines the rule, the business supplies the data it needs.

An industry has **two halves**: the base's (`industry.py`) and each app's own (for ContentBu: `pack.py` with networks,
hard and advisory rules, and `prompts/*.j2`). The pack takes the industry half from the `industry` it receives.

An app registers on the base as a **plugin** (`agentbu.plugin`), found through the entry-point group `agentbu.apps`. The
deployment runs one backend process; each app adds its routes to it. Services are not split.

Adding an industry takes minutes: creating `agentbu/industries/<industry>/INDUSTRY.md` triggers a **Kiro hook** that
builds both folders (no code changes), verifies them and documents them in the READMEs. The demo shows it live with a
third industry, **restaurant**.

## Layout

```
contentbu/                                  # the repository
├── docs/                                   # product brief, restructure brief, kiro-log.md (build log), reviews
├── .kiro/
│   ├── steering/                           # product, tech, structure, testing, privacy, new-industry
│   ├── hooks/                              # new-industry, EN/ES strings check
│   ├── agents/                             # honesty-reviewer
│   ├── scripts/                            # verify_industry.py
│   └── specs/                              # one folder per spec (older ones are history; see the note at the top of each)
├── agentbu/                                # the base
│   ├── backend/                            # pyproject, alembic (one migration chain), agentbu/, tests/
│   └── industries/
│       ├── construction/                   # industry.py, README.md, businesses/master-of-the-fixes/profile.json
│       └── professional-services/          # industry.py, README.md, businesses/contabu/profile.json
└── apps/
    ├── contentbu/
    │   ├── backend/                        # pyproject (entry point agentbu.apps), contentbu/, tests/, scripts/
    │   ├── industries/<industry>/          # pack.py, prompts/*.j2, README.md
    │   ├── web/                            # React + Vite PWA
    │   ├── private-capture/                # filter, summarize, review, send; copyable on its own
    │   └── scripts/                        # end-to-end checks (seed, serve, cleanup fictional businesses)
    └── supportbu/                          # README only
```

Git-ignored local folders (`.local/`, `.env`, `.venv`, `node_modules`) sit beside the code they belong to; the root
`.local/` holds screenshots and outputs of the end-to-end checks.

The new-industry hook fires on creating `agentbu/industries/<industry>/INDUSTRY.md`.

## Industries at a glance

- `professional-services`: sources in, text and data carousels out. LinkedIn, X. Business: ContaBu. Hard rules: no
  personalized tax advice; every number cites its source.
- `construction`: real photos in, bilingual photo posts and informative cards out. Instagram, Facebook. Business:
  Master of the Fixes. Hard rules: license number on every promotional post (CSLB in California); only real projects.

## Kept on purpose

The `cbt_` token format, database names, the browser storage keys `contentbu.*`, the MCP server name "ContentBu", the
ports and every route path.
