# AgentBu

The base for agents that know each small business inside out, never invent, and never mix or leak its data. The apps that sit on it are in
[`../apps/`](../apps/).

| Folder | What it is |
|---|---|
| `backend/` | The Python package `agentbu`: models and repository (one memory per business), auth and tokens, rate limits, deterministic checks and the honesty validator, the industry loader, profiles and business facts, photo handling, log redaction, the FastAPI factory and the plugin protocol. One Alembic migration chain. |
| `industries/<industry>/` | What a business in a trade has, shared by both apps: `industry.py` (rule data fields, required lines, languages, trade terms), `businesses/<business>/profile.json`, a README. |

## Rules of the base

- **It imports no app.** An app registers as a plugin found through the entry-point group `agentbu.apps`. Tests fail if
  anything under `agentbu/` imports an app, and if any file there names one.
- **It names no app and no industry.** The industry data in `industries/` is the one place where an industry is named.
- **Nothing is invented.** Every claim traces to a captured source; numbers need a verified claim; required lines (for
  example a license number) are checked, not hoped for.
- **One server.** The deployment runs one backend process; each app adds its routes to it.

## Run the base suite

```
cd backend
python3.14 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest
```

It needs only this package. More in `backend/README.md`.

## The tools every app can use

| Tool | Where (`backend/agentbu/`) | What it gives an app |
|---|---|---|
| Business memory | `repository.py`, `schemas.py`, `models.py` | The business, its profile and public facts, its captures and claims |
| AI client | `components/nebius.py`, `components/fakes.py` | One model client with a daily cost cap, a call log and a fake for tests |
| Honesty checks | `checks/` | Number coverage, required lines, own voice, **never a price**, **no private facts**; one registry |
| Never a price | `tools/prices.py`, `tools/guard.py` | `find_prices` (code, English and Spanish) and `guard_answer` (code, then a model review; a refused answer becomes a fixed sentence) |
| Public or private | `tools/facts.py` | `public_facts`, `public_context` and `leaked_private_values`: only the name, the contact facts and `public_info` (services, hours, areas) may be said to a stranger |
| Owner hand-off | `tools/handoff.py` | An item the owner sees and acts on (`open`, `seen`, `done`), scoped to one business, never logged |
| Public access | `tools/public.py` | `public_router`: a declared business, App Check, limits per address and per business, a cap on public spend, no cookies; and `ModeDep` for demo or live (judges' code) |
| Tokens, limits, plugin | `auth/`, `limits.py`, `plugin.py` | Protect the owner's routes; register an app |

## Build an agent on AgentBu

1. Ask Kiro in the chat to create `apps/<name>/APP.md` with a few lines: what the app does, who talks to it, which tools it uses.
   It must be Kiro that creates the file: Kiro's file hooks respond only to changes made by the agent, not to a file you create or
   paste in the editor ([hook types](https://kiro.dev/docs/hooks/types/)).
2. A Kiro hook builds the skeleton from it (or run `python .kiro/scripts/new_app.py <name>`): a plugin, one health route, an empty
   migration branch, tests, a README and a steering note.
3. Import only the modules listed in `agentbu.PUBLIC_MODULES`. Write only what is specific to your app.
4. Verify with `python .kiro/scripts/verify_app.py <name>`.

The recipe and the rules are in `../.kiro/steering/new-app.md`. The first app came first, and the skeleton was extracted from it;
a test reads every folder under `apps/` and checks that each has the same shape.

## Add an industry

Ask Kiro in the chat to create `industries/<slug>/INDUSTRY.md` with a short description (Kiro's file hooks respond only to files
the agent creates, not to ones you create in the editor). A Kiro hook builds both halves (this folder's and the app's) and verifies
them; no code changes. See `../.kiro/steering/new-industry.md`.
