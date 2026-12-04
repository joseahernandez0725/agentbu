# ContentBu

An AI ghostwriter for small businesses. It captures what the owner already researches (in ChatGPT or Claude, in a browser,
in photos) and turns it into **educational posts for the owner's customers**, in the owner's voice. Every claim links to
its source; nothing is invented. Code checks every post before the owner sees it: no invented numbers, no prices, no offers.
ContentBu never publishes: the owner copies the post (**Copy caption**) and posts it.

**Try it:** https://contentbu.web.app. Under *Or look around a demo*, pick *Demo Home Repairs* to see its idea board and its drafts,
read-only and with their sources. Built on the AgentBu skeleton: see the [root README](../../README.md).

**How it was built:** with Kiro, from specs in `.kiro/specs/`. See [KIRO.md](../../KIRO.md).

**Also available: the MCP connector.** From ChatGPT or Claude, the owner says "save this for content" and the research reaches
ContentBu with its sources. It needs the owner's token, so it is not part of the judges' demo.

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

On Windows the interpreter is `.venv/Scripts/python.exe` and `npx` is `npx.cmd`. The Kiro hooks that run tests on
save go through `node .kiro/scripts/run_hook.mjs`, which picks the right one on Windows, Linux and macOS (only Node is
needed on PATH). For example, from the repository root:

```
node .kiro/scripts/run_hook.mjs vitest apps/contentbu/web --run src/i18n.test.tsx
node .kiro/scripts/run_hook.mjs pytest apps/contentbu/backend apps/contentbu/backend tests/test_transactions_drift.py -q
```

## Built before the shape, brought into it

ContentBu came first. The base was extracted from it, and then the new-app hook's skeleton was extracted from it, so ContentBu was
not built by the hook. Task 17 of the lean-base spec brought it into the shape the hook produces for every app, and a test now
proves it for every folder under `apps/`.

What it has in common with every app the hook builds:

- `backend/contentbu/plugin.py`, the target of the entry point `agentbu.apps`
- `backend/contentbu/api/health.py`: `GET /api/contentbu/health` answers `{"app": "contentbu", "ok": true}` with no database and no token
- `backend/contentbu/migrations/versions/`: the app's own Alembic branch. It starts empty. The six tables the app owns were created by
  revisions `0001` to `0008` of the base's chain, before the app had a branch; those revisions are not rewritten
- `backend/tests/test_app_shape.py`, and the note `.kiro/steering/contentbu.md`
- imports from the base only the modules listed in `agentbu.PUBLIC_MODULES`, and names no other app

Where it differs, on purpose: it has no `APP.md` (the README above describes it), and it has a web app, a private-capture folder and
industry packs that the skeleton does not create.

## Names that stay

The `cbt_` token prefix, the browser storage keys `contentbu.*`, the MCP server name "ContentBu", the database names, the
ports and every route path.
