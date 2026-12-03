# reviewbu

ReviewBu drafts a reply to one public review of a small business, using only what the business has made public. It thanks the reviewer, answers what the review asks about the business's services, hours or service area, never gives a price, a discount or anything free, never promises a result, and never repeats private details from the review. The owner reads each draft, edits it if needed and approves it before it is posted; nothing is posted for the owner. It works in English and Spanish.

An app on the AgentBu base. It registers one plugin in the entry-point group `agentbu.apps` and uses only the base's public
tools (`agentbu.PUBLIC_MODULES`). The developer guide is `.kiro/steering/new-app.md`; this app's note is
`.kiro/steering/reviewbu.md`.

## Layout

```
apps/reviewbu/
├── APP.md                     what the app does, who talks to it, which tools it uses
└── backend/
    ├── pyproject.toml         entry point: agentbu.apps -> reviewbu.plugin:plugin
    ├── reviewbu/
    │   ├── plugin.py          the plugin (name, register, lifespan)
    │   ├── api/health.py      GET /api/reviewbu/health
    │   └── migrations/versions/   this app's own Alembic branch (empty until the app has a table)
    └── tests/test_app_shape.py
```

## Run its tests

From `apps/reviewbu/backend`, with the base's virtualenv (the app needs nothing else yet):

```
../../../agentbu/backend/.venv/Scripts/python -m pytest -q      # Windows
../../../agentbu/backend/.venv/bin/python -m pytest -q          # Linux, macOS
```
