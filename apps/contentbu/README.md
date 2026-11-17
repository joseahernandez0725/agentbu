# ContentBu

An AI ghostwriter for small businesses. It captures what the owner already researches (in ChatGPT or Claude, in a browser,
in photos) and turns it into **educational posts for the owner's customers**, in the owner's voice. Every claim links to
its source; nothing is invented. ContentBu never publishes: the owner copies the post and posts it ("Copy & open").

ContentBu is the first app on the [AgentBu base](../../agentbu/). It is a folder of its own:

| Folder | What it is |
|---|---|
| `backend/` | The Python package `contentbu`: captures, ideas, posts, publishing, the MCP connector. It registers on the base's one server through the entry point `agentbu.apps`. |
| `web/` | The PWA (React + Vite), phone first, English and Spanish. |
| `private-capture/` | Filters personal text on the device before anything is sent. Copyable on its own. |
| `industries/<industry>/` | ContentBu's half of each industry: `pack.py` (networks, hard and advisory rules, checks) and the four prompts. The shared half is `../../agentbu/industries/<industry>/`. |
| `scripts/` | End-to-end checks that seed fictional businesses and serve the real app on a port you choose. |

## Run it

From `backend/` (see its README for the settings file and the first-time setup):

```
.venv/bin/uvicorn agentbu.api.app:create_default_app --factory --port 8001 --no-access-log
```

From `web/` (proxies `/api` to `localhost:8001`). Install `private-capture/` first: the PWA type-checks against it and
uses its `firebase` dependency.

```
(cd ../private-capture && npm ci)   # once
npm ci                              # once
npm run dev
```

## Test it

```
cd backend && .venv/bin/python -m pytest              # the app suite
cd ../../../agentbu/backend && .venv/bin/python -m pytest   # the base suite (needs only agentbu)
cd ../../apps/contentbu/web && npx vitest --run
cd ../private-capture && npx vitest --run
```

Both Python suites use the same test database: run them one after the other.

## Names that stay

The `cbt_` token prefix, the browser storage keys `contentbu.*`, the MCP server name "ContentBu", the database names, the
ports and every route path.
