# AgentBu

The base for agents that know one small business and never invent or leak anything. The apps that sit on it are in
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

## Add an industry

Create `industries/<slug>/INDUSTRY.md`. A Kiro hook builds both halves (this folder's and the app's) and verifies them;
no code changes. See `../.kiro/steering/new-industry.md`.
