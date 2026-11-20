# supportbu

SupportBu answers one prospective customer of a small business, live, using only what the business has made public. It answers
questions about services, hours, service area and contact, never gives a price, gathers what the owner needs to prepare a quote (the
job, the area, the timing, a name and a way to reach the customer), hands the request to the owner and ends the conversation. The
owner sees the requests in a small private view and marks them seen or done. It works in English and Spanish.

An app on the AgentBu base. It registers one plugin in the entry-point group `agentbu.apps` and uses only the base's public
tools (`agentbu.PUBLIC_MODULES`). The developer guide is `.kiro/steering/new-app.md`; this app's note is
`.kiro/steering/supportbu.md`.

## Layout

```
apps/supportbu/
├── APP.md                     what the app does, who talks to it, which tools it uses
└── backend/
    ├── pyproject.toml         entry point: agentbu.apps -> supportbu.plugin:plugin
    ├── supportbu/
    │   ├── plugin.py          the plugin (name, register, lifespan)
    │   ├── api/health.py      GET /api/supportbu/health
    │   └── migrations/versions/   this app's own Alembic branch (empty until the app has a table)
    └── tests/test_app_shape.py
```

## Run its tests

From `apps/supportbu/backend`, with the base's virtualenv (the app needs nothing else yet):

```
../../../agentbu/backend/.venv/Scripts/python -m pytest -q      # Windows
../../../agentbu/backend/.venv/bin/python -m pytest -q          # Linux, macOS
```
