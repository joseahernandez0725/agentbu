# Tasks: restructure

Approved answers to the design's questions: 1 yes (K9 scans `agentbu/` without `industries/`, plus a second scan over
the ContentBu app code); 2 models, repository, schemas and origin stay whole; 3 layout agreed; 4 second variable
`CONTENTBU_INDUSTRIES_DIR`, the owner's private tree is re-split by the reviewer; 5 agreed, `Network` split deferred;
6 agreed, `.env` is moved by the owner (task 3.9); 7 `agentbu.access` and title "AgentBu", no allow-list; 8 root
README in phase 5; 9 and 10 fine, deployment spec paths updated in phase 5.

Two checkpoints. Stop at each for review and a commit: **A** after task 4.3, **B** after task 5.9.

Baseline (task 0.1), taken 16 Nov 2026 before any change: backend 870 passed, PWA 223 tests in 13 files,
private-capture 413 tests in 22 files. Saved in `.local/restructure/` (git-ignored).

## Phase 0: baseline

- [x] 0.1 Run the three suites, save the sorted backend test ids, the OpenAPI `paths` hash (routes, methods, bodies)
  and a snapshot of both packs (languages, rule data fields, required lines, hard and advisory rules, networks,
  check slugs, prompt hashes). _R1, R9_

## Phase 1: split

Done in a different order than planned: the files were moved first with `git mv` (phase 2), then the splits were made at the
destinations (phase 1), then imports were rewritten (phase 3). One working tree, one commit, so history follows by content
similarity either way. The three suites were run at the end, not after each task.

- [x] 1.1 `industries/` data folders and `Industry` loader: add `style/industry.py` (`load_industry`), `industry.py`
  per industry holding the rule data fields, license validators, required lines, languages, trade terms. _R5_
- [x] 1.2 Pack composition: `build_pack(industry)` in each pack; the loader loads the industry first. Compare with the
  phase 0 snapshot. _R5.3_
- [x] 1.3 Settings, limits, `deps`, `fakes` and `app` split into base and app parts inside the package; plugin
  protocol and `ContentBuPlugin`; entry-point discovery. _R6_
- [x] 1.4 Env: `AGENTBU_INDUSTRIES_DIR`, legacy `CONTENTBU_APPS_DIR` with one warning, `CONTENTBU_INDUSTRIES_DIR`,
  `AGENTBU_ENV_FILE`, a clear message naming every place `.env` was looked for. _R3_

## Phase 2: mechanical move (`git mv` only, no content edits)

- [x] 2.1 `git mv` the package files, Alembic, tests, scripts, web, private-capture, industries and root scripts to
  their destinations (design sections 3 and 4). _R2, R8.1_

## Phase 3: rewrite imports and configuration

- [x] 3.1 Rewrite imports by the module table. Base modules become `agentbu.x`; app modules stay `contentbu.x`.
- [x] 3.2 Two `pyproject.toml` files, entry point `agentbu.apps`.
- [x] 3.3 `alembic.ini`, `alembic/env.py`, `agentbu.testing.fixtures`, two conftests; Alembic folder from the package.
- [x] 3.4 Rename `agentbu.access` and the title; reword comments and docstrings so the base names no app.
- [x] 3.5 Move untracked local files by name, except `.env` (3.9): `node_modules`, `.local` folders,
  `firebase-config.local.json`. Delete stale caches. Create both venvs.
- [x] 3.6 Base suite split from app suite (by imports); helpers go with their suite.
- [x] 3.7 Web and private-capture: paths in comments, scripts and `.env.example`.
- [x] 3.8 `apps/supportbu/README.md` placeholder.
- [x] 3.9 **[OWNER]** Move the `.env` (command in the checkpoint A report). Kiro cannot name that file.

## Phase 4: new tests and verification

- [x] 4.1 New tests: base never imports an app (AST); base names no app; K9 on `agentbu/` without `industries/`;
  second scan over `apps/contentbu/`; middleware order; kept names (`cbt_`, `contentbu.*` keys, MCP name); route
  table and pack snapshot; legacy env warning; `.env` not-found message; private-capture copy test. _R4, R6, R7_
- [x] 4.2 Base suite with only `agentbu` installed; app suite; web; private-capture; type checks; Alembic round
  trip; app starts on an unused port; MCP `initialize`.
- [x] 4.3 **Checkpoint A.** Report results and the commands that changed. Stop.

## Phase 5: configs, hooks, steering, agents, scripts, READMEs, deployment spec

- [x] 5.1 Hooks `en-es-strings-check` and `new-industry` (new trigger path, two halves).
- [x] 5.2 Steering: `structure`, `testing`, `tech`, `product`, `new-industry`.
- [x] 5.3 Agent `honesty-reviewer` scope.
- [x] 5.4 `.kiro/scripts/verify_industry.py` and the root scripts now in `apps/contentbu/scripts/`.
- [x] 5.5 READMEs: base, ContentBu, backend of each, web, private-capture, industries, SupportBu; root `README.md`.
- [x] 5.6 `i18n-review.mjs` and its generated header; `.env.example` files.
- [x] 5.7 Deployment spec paths. Notes at the top of the five older specs. `.gitignore` reviewed.
- [x] 5.8 `docs/kiro-log.md` entry.
- [x] 5.9 **Checkpoint B.** Search for stale paths, a fresh clone run, report, commands that changed. Stop.

## Checkpoint B results (16 Nov 2026)

Fresh copy of the tracked and new files (no `.env`, no `node_modules`, no venv) in a temporary folder, installed from
scratch: base suite 200 passed (venv with only `agentbu`), app suite 718 passed and 1 skipped (the private-capture copy
test skips until `npm ci` has run there; after it, it passes), private-capture `npm ci` + `tsc` + 413 tests, PWA `npm ci` +
`tsc` + 223 tests. The PWA needs `private-capture` installed first (it type-checks against it); the ContentBu README says
so. `.gitignore` reviewed: its patterns are unanchored or root-anchored and name no old folder; no change.
