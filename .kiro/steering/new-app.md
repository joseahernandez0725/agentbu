---
inclusion: auto
name: new-app
description: Recipe for creating a new app on AgentBu (apps/<name>/) from an APP.md description, and the developer guide for building an agent on AgentBu. Use when the owner adds apps/<name>/APP.md, or asks to add, build or check an app, or how to build an agent on AgentBu.
---
# New app recipe, and how to build an agent on AgentBu

AgentBu is a **skeleton**: the base (`agentbu/`) knows one small business and never invents or leaks anything. An app is a Python
package on top of it. The hook `.kiro/hooks/new-app.json` fires when `apps/<name>/APP.md` is created **by the agent**, and so does any chat that
adds an app: both follow this file. Twin of `new-industry.md`.

**How to start: ask Kiro in the chat.** Kiro's file triggers respond only to changes made by the agent; a file the owner creates or
pastes in the editor never fires them (https://kiro.dev/docs/hooks/types/). So say in the chat: "create `apps/<name>/APP.md` with
this text: ..." and Kiro creates the file, which fires the hook. If you created it by hand, ask Kiro to run the recipe (or run
`python .kiro/scripts/new_app.py <name>`).

## Developer guide: build an agent in six steps

1. **Describe it.** Ask Kiro in the chat to create `apps/<name>/APP.md` with a few lines of plain text: what the app does, who talks
   to it, which tools it uses (only a file the agent creates fires the hook).
2. **Let the hook build the skeleton** (or run `python .kiro/scripts/new_app.py <name>`). You get a plugin, one health route, an
   empty migration branch, tests, a README and a steering note.
3. **Pick the base's tools** (below). Import only the modules listed in `agentbu.PUBLIC_MODULES`.
4. **Write only what is specific to your app**: its routes, its prompts, its own tables (in its own Alembic branch).
5. **Run its tests** from `apps/<name>/backend` with the base's virtualenv (`.venv/Scripts/python` on Windows, `.venv/bin/python`
   elsewhere): `python -m pytest -q`.
6. **Verify**: `python .kiro/scripts/verify_app.py <name>` checks the shape, the public-imports rule and the guards.

### The base's tools

| Tool | Where | Use it to |
|---|---|---|
| Business memory: profile, public facts, industry | `agentbu.repository`, `agentbu.tools.facts` | read what the business is; say only its public facts to a stranger |
| AI client with a daily cap, a call log and a fake | `agentbu.components.nebius`, `agentbu.components.fakes` | call the model; test without one |
| Honesty checks and the check registry | `agentbu.checks` | check every output (number coverage, required lines, own voice) |
| **Never a price** | `agentbu.tools.prices`, `agentbu.tools.guard` | clear every answer to a customer (`guard_answer`) |
| **Public or private** | `agentbu.tools.facts` | `public_context(profile)` for the model; `leaked_private_values` for the answer |
| **Owner hand-off** | `agentbu.tools.handoff` | leave an item the owner sees and acts on |
| **Public access** | `agentbu.tools.public` | mount routes for strangers with limits (`public_router`); demo or live (`resolve_mode`) |
| Tokens, rate limits, plugin registration | `agentbu.auth`, `agentbu.plugin` | protect the owner's routes |
| Industries and demo businesses | `agentbu/industries/` | trade data shared by every app |

## Stop conditions (do these before anything else)

- `<name>` is not lower-case letters, digits and hyphens: stop and ask.
- `apps/<name>/backend/` already exists, or `<name>` is the name of an installed plugin: stop and ask. Never overwrite an app.
- `APP.md` would need a **base change** (a new tool, a table, a route in the base): do not build the app and do not touch the base.
  Say what is missing and why, and stop.
- Never edit `agentbu/backend/`, another app, `deploy/`, `alembic.ini` or an existing industry. Name no other app in anything you write.
- Never create an app named `zz-*` except from the verification test or the owner's explicit request (`zz-throwaway` is the throwaway
  of the hook's check and is deleted after).

## Input: `apps/<name>/APP.md`

Short plain text. It is the only source of the app's facts. The first paragraph becomes the description in the README and the steering
note; bullet lines under a heading that contains "tool" become the "Tools it uses" list.

## Output: build exactly this (the App_Shape)

```
apps/<name>/
├── APP.md                                      # the input, stays
├── README.md                                   # what it is, the layout, how to run its tests
└── backend/
    ├── pyproject.toml                          # name <name>; depends on "agentbu"; entry point agentbu.apps: <name> = "<pkg>.plugin:plugin"
    ├── <pkg>/                                  # <pkg>: the name with hyphens as underscores
    │   ├── __init__.py
    │   ├── plugin.py                           # a class with name, register, lifespan, migrations_dir; `plugin = ...`
    │   ├── api/__init__.py
    │   ├── api/health.py                       # GET /api/<name>/health -> {"app": "<name>", "ok": true}; no database, no token
    │   └── migrations/versions/.gitkeep        # this app's own Alembic branch; no revision until the app has a table
    └── tests/test_app_shape.py                 # plugin loads, name == folder, health answers, the shape check passes
.kiro/steering/<name>.md                        # a note: what it is, its tools, its rules
```

The files come from the templates in `.kiro/templates/new-app/` through `.kiro/scripts/new_app.py <name>`; **do not write them by
hand**. After the script, edit only the placeholders it could not fill (a `TODO(owner)` line in the steering note, for example) from
what APP.md says. Invent nothing.

## After building: verify, then report

From the repository root, with the base's virtualenv (`agentbu/backend/.venv/Scripts/python` on Windows,
`agentbu/backend/.venv/bin/python` on Linux or macOS):

```
<python> .kiro/scripts/verify_app.py <name>
```

`verify_app.py` checks the App_Shape, that the app imports only `agentbu.PUBLIC_MODULES` and no private name, that it names no other
app, runs the app's tests, and runs the base's guards (`test_agnostic_base.py`, `test_all_apps_shape.py`). Report each result
(pass/fail, counts). A failure is reported with its message, not hidden. Then list what the app still needs (its own tables, its
routes, its prompts).

## The rules every app keeps (from `privacy.md` and `product.md`)

Never invent a number, a client or a project. Never expose a private fact to a stranger. Every answer to a customer goes through
`guard_answer`. Own tables go in the app's own branch. Owner-facing strings exist in English and Spanish. ContentBu came first and
the skeleton was extracted from it; the all-apps test proves the shape, not the history.
