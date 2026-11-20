# lean-base: the Inventory (task 10, Checkpoint 2)

Written on 19 Nov 2026, branch `esqueleto`. **Nothing has moved.** This file lists what would move out of the base, what stays, and
why, so the owner can look before task 11 starts. Every fact below was read from the code or measured on this computer; the
helper scripts and raw outputs are in `.local/lb-*.txt` and `.local/*.py` (git-ignored).

How to read it: **Moves** (section 3) is the list to approve. **Decisions** (section 8) are the places where this file differs from
`design.md` or where the owner can flip a recommendation. **SupportBu** (section 7) is the result of the check the owner asked for:
no item that moves is imported by SupportBu.

## 1. Baseline (taken today, before any move)

Command pattern: output redirected to `.local/lb-<suite>.txt` and read from the file (the terminal echo is unreliable on this computer).
`docs/lean-base-baseline.md` (task 1) holds the older counts (base 206, ContentBu 786) taken **before** tasks 2 to 8 added tests; the
table below is the reference from here on (tasks 16 and 20 compare to it).

| Suite | How it was run | Passed | Failed | Skipped |
|---|---|---|---|---|
| Base (`agentbu/backend`) | from `apps/contentbu/backend`, `pytest -c agentbu/backend/pyproject.toml --rootdir agentbu/backend agentbu/backend/tests` | **398** | 1 | 0 |
| ContentBu backend | `apps/contentbu/backend`, its venv, `pytest` | **792** | 3 | 0 |
| ContentBu web | `apps/contentbu/web`, `npm.cmd test` | **306** (23 files) | 0 | 0 |
| Private capture | `apps/contentbu/private-capture`, `npm.cmd test` | **412** (20 of 22 files) | 3 | 0 |
| SupportBu backend | from `apps/contentbu/backend`, `pytest -c apps/supportbu/backend/pyproject.toml --rootdir apps/supportbu/backend apps/supportbu/backend/tests` | **133** | 0 | 0 |
| SupportBu web | `apps/supportbu/web`, `npm.cmd test` | **44** (5 files) | 0 | 0 |

Totals: base 399 tests, ContentBu 795, web 306, private capture 415, SupportBu 133 and 44.

**SupportBu backend needs the database to count fully.** Run from its own folder it finds no settings file, so 40 database tests are
skipped (93 passed, 40 skipped). Run from `apps/contentbu/backend` (same trick as the base suite) all 133 pass. Use the second form
for every later comparison.

**Failures by name.**

| Failure | Suite | Kind |
|---|---|---|
| `test_deploy_config.py::test_d7_seeding_the_shipped_unfilled_profile_exits_non_zero_and_names_the_file` | ContentBu | known Windows: path separator |
| `test_private_capture_standalone.py::test_the_folder_type_checks_and_passes_its_tests_when_copied_alone` | ContentBu | known Windows: symlink privilege (WinError 1314) |
| `h5.property.test.ts`: "H5: the token does not leak > it appears ..." (1 test) | Private capture | known Windows: 5000 ms timeout |
| `h6.property.test.ts`: "H6: what is sent is what was seen > the ..." and "> after ..." (2 tests) | Private capture | known Windows: 5000 ms timeout |
| `test_public_facts_property.py::test_the_check_agrees_with_the_function` | Base | Hypothesis, a short random substring (listed for Team A, not fixed here) |
| `test_photo_privacy_property.py::test_k1_privacy_boundary_for_photos` | ContentBu | Hypothesis, a short random substring (listed for Team A, not fixed here) |

The two Hypothesis tests fail by chance: they passed in task 1 and at Checkpoint 1. The private-capture count differs from task 1
(4 failures then, 3 now) because those timeouts depend on load. No failure outside this list. Nothing was fixed or hidden.

**Migrations and snapshots** (unchanged since task 1; see `docs/lean-base-baseline.md` for the hashes): `0001` to `0007` with the
SHA-256 hashes recorded there, then `0008` (this spec, additive); ContentBu's OpenAPI snapshot is 24 routes, `paths` hash
`63890da06e897c127765602468b76cdc3c3ff951257171ce8fd339e67fcaba45`. `git status` today: only the two spec files edited in this
session (`.kiro/specs/lean-base/tasks.md`, `.kiro/specs/supportbu/tasks.md`) plus this file.

## 2. The rules this Inventory obeys (brief, Part A)

1. No behaviour change for ContentBu: routes, responses, stored data and existing tests stay.
2. `0001` to `0007` are never touched; only code moves, on the same `Base` and metadata. No `DROP`, `RENAME` or `stamp`.
3. The Inventory comes first and the plan stops after it (this file).
4. The guards get stronger: the base still imports no app and names no app or industry, and its tests fail if a ContentBu model is
   in the base again.

**The test used to decide an item.** An item moves when (a) only ContentBu imports it (scan of every `from agentbu... import` in the
base, ContentBu and SupportBu, by syntax tree), (b) no table or constraint of `0001` to `0007` depends on it, and (c) the move needs
no migration. An item that fails (a) or (b) stays, and the reason is written next to it. Items that pass the test but that the
brief or Team A named as base tools stay too, and are listed in section 8 so the owner can flip them.

## 3. What moves

All destinations are under `apps/contentbu/backend/contentbu/`. Sizes are non-blank lines.

### 3.1 Models (`agentbu/models.py`, 389 lines, **123 move**)

| Model (table) | Lines | Destination | Why |
|---|---|---|---|
| `Idea` (`ideas`) | 17 | `models.py` | Brief; only ContentBu has ideas |
| `IdeaCapture` (`idea_captures`) | 13 | `models.py` | Join table of `Idea` |
| `ContentPost` (`content_posts`) | 41 | `models.py` | Brief |
| `Claim` (`claims`) | 22 | `models.py` | Owner's answer to Question 15: it has a foreign key to `content_posts` and a relationship with `ContentPost` |
| `AdvisoryFlag` (`advisory_flags`) | 13 | `models.py` | Brief; belongs to a post |
| `OwnerEdit` (`owner_edits`) | 17 | `models.py` | Brief; belongs to a post |

They stay on the same `agentbu.models.Base` (same naming convention, same metadata). The tables, columns, constraints and indexes
do not change: `0001` to `0007` create them and are not touched. The model helpers (`_uuid_pk`, `_created_at`, `_updated_at`,
`_business_fk`, `_jsonb_default`) become public in task 11 so the moved models can use them; the old names stay as aliases until
task 14 ends.

**Note on the brief.** The brief's "stays" list names `Claim`. The owner's answer to Question 15 moves it. This Inventory follows the
answer.

**What stays that refers to a moved table (Requirement 8.3).** None. `claims` was the only table that stayed in the brief and
pointed at a moved one (`claims.content_post_id` to `content_posts`); with `Claim` moving too, the arrows run one way only: every
moved table points at a staying table (`businesses`, `captures`), and no staying table points at a moved one. Verified in
`models.py`: `Business`, `BusinessProfile`, `Capture`, `CapturePhoto`, `DiscardedCounter`, `NebiusCallLog`, `ApiToken`, `RateEvent`,
`OwnerHandoff` and `PublicRateEvent` have no relationship or foreign key to a moved class. In the database the foreign keys are what
`0001` created; they are untouched.

### 3.2 Modules

| Module | Lines | Destination | Why | Imported by (outside itself) |
|---|---|---|---|---|
| `captions.py` | 9 | `contentbu/captions.py` | The Caption is a post's text | base: `postcheck.py` only (moves with it). ContentBu: 4 files |
| `postcheck.py` | 37 | `contentbu/postcheck.py` | Builds the Caption, the check context and the report of a post | base: none. ContentBu: 8 files |
| `claims.py` | 72 | `contentbu/claims.py` | Resolves a post's claims to captures. **Correction to the design:** it said "stay while checks use them", but no check imports `claims.py` (the checks use `RetainedClaim`, which is in `schemas.py` and stays) | base: its own test only. ContentBu: 6 files |
| `CheckPack` (a protocol in `style/types.py`, 6 lines) | 6 | `contentbu/postcheck.py` | Only `postcheck.py` uses it | base: `postcheck.py` only |

`agentbu/__init__.py`: `"agentbu.claims"` leaves `PUBLIC_MODULES` in task 12 or 13, in the same step that moves the module. The other
modules above were never in that list.

### 3.3 Schemas (`agentbu/schemas.py`, 469 lines, **232 move**, 29 items)

Class names do not change, so OpenAPI component names and the `paths` hash do not change.

| Items | Lines | Why |
|---|---|---|
| `IdeaStatus`, `PostStatus`, `TITLE_MAX_LENGTH`, `clip_title` | 15 | Idea and post vocabulary. (`clip_title` cuts an idea title to the `ideas.title` limit.) |
| `SourceLinkIn`, `CaptureSubmitIn`, `ExtensionCaptureIn`, `AddSourcesIn` | 29 | ContentBu's capture request bodies. `SourceLinkIn` is used only by these three. (The design left the last three "to be decided": they move; no base code or test other than the two schema tests uses them.) |
| `IdeaOut`, `CaptureSubmitOut` | 27 | Idea responses |
| `FailedCheckOut`, `ClaimSourceOut`, `ClaimOut`, `AdvisoryFlagOut`, `ContentPostOut`, `DroppedClaimOut`, `GeneratedPostOut` | 86 | Post responses |
| `NetworkOut`, `MeOut`, `DemoBusinessOut`, `AppSetupOut` | 30 | ContentBu's `GET /app`, `/api/me`, `/api/demo-businesses` shapes (networks and industries of the PWA) |
| `GeneratePostIn`, `AttachResearchIn`, `MarkPostedIn`, `EditPostIn` | 26 | Post and idea request bodies |
| `RawClaim`, `RawPost`, `OwnerEditMemory`, `GenerationMemory` | 19 | The generator's internal types. `RawClaim` also leaves because its only base user is `claims.py`, which moves |

**Stays in `schemas.py`:** `ApiModel`, `BusinessOut`, `BusinessFacts`, `PublicInfo` (+ its limits), `ProfileFields`, `UpdateProfileIn`,
`BusinessProfileOut`, `OwnerLanguage`, `SourceLinkOut`, `photo_path`, `CaptureOut`, `DiscardedCountOut`, `NebiusCallLogOut`,
`RetainedClaim`. Reasons: they describe tables that stay (business, profile, capture, call log); `RetainedClaim` is the input of
every check; `SeedFile`-style loading (`seed.py`) uses `ProfileFields`. ContentBu imports several of them from the base and will keep
doing so (all are on `PUBLIC_MODULES` through `agentbu.schemas`).

### 3.4 Repository (`agentbu/repository.py`, 807 lines, **430 move = 53 %**)

The design said "about 900 lines of ideas and posts"; the measured number is 430 of 807 non-blank lines (the brief's 900 was the
file's total including blanks). They move into `ContentRepository(MemoryRepository)` in `contentbu/repository.py` (the design's
choice: a subclass, so ContentBu's services keep calling one object).

| Group | Lines | Items |
|---|---|---|
| Idea methods | 113 | `add_idea` 20, `get_idea` 3, `attach_capture_to_idea` 32, `list_ideas` 13, `update_idea_status` 13, `list_rejected_ideas` 2, `transition_idea_status` 30 |
| Post methods | 155 | `save_post` 50, `get_post` 3, `list_posts` 16, `apply_post_edit` 53, `transition_post_status` 33 |
| Owner-edit methods | 29 | `add_owner_edit` 18, `list_owner_edits` 11 |
| Mixed methods (section 5) | 52 | `list_posts_citing_capture` 24, `apply_capture_sources` 28 |
| Helpers | 37 | `_get_idea` 10, `_get_post` 13, `_require_captures` 14 (only the moved methods call it) |
| Inputs, errors, constants | 44 | `IdeaInput` 6, `ClaimInput` 4, `AdvisoryFlagInput` 4, `PostInput` 14, `PostComplianceUpdate` 7, `StatusConflictError` 5, `AlreadyAttachedError` 2, `IDEA_STATUSES` 1, `POST_STATUSES` 1 |

**Stays in `MemoryRepository`** (about 377 lines): `__init__` and `photo_store`, `upsert_business_profile`, `get_business`,
`update_profile`, `get_style_pack_slug`, `get_profile`, `add_capture`, `list_captures`, `get_capture_ids`, `get_capture`,
`get_capture_trust` (see 5), `get_discarded_count`, `increment_discarded`, `log_nebius_call`, `list_nebius_logs`, `nebius_cost_since`,
`_commit`; and `BusinessProfileInput`, `CaptureInput`, `CaptureTrust`, `NebiusLogInput`, `NotFoundError`, `PersonalCaptureError`.

### 3.5 Tests that move or split

ContentBu's own tests (795) are already in the app and do not move. These are the **base** tests that touch moved code.

| Base test file | Tests | What happens |
|---|---|---|
| `test_claims.py` | 7 | **Moves whole** to `apps/contentbu/backend/tests/test_claims.py` (it tests `claims.py`) |
| `test_repository_smoke.py` | 5 | 4 move to the app (they use ideas, posts, claims). `test_captures_and_ideas_are_business_scoped` is **mixed**: its capture half stays as a new base test `test_captures_are_business_scoped` (+1 in the base). `test_personal_capture_never_persisted_and_counter` stays |
| `test_memory_isolation_property.py` | 1 property | The whole property (captures, ideas, posts, edits, logs) moves to the app on `ContentRepository`. The base gets a **new, smaller** isolation property for what it owns (captures, call logs, handoffs, profile): +1 in the base. This is the one place a test is added, because the base must keep proving isolation by itself |
| `test_models.py` | 9 | Stay, but three change: `test_metadata_contains_all_tables` (expected tables lose 6 and the app's test gets the 6), `test_check_constraints` (the `ideas` and `content_posts` lines move), `test_claim_source_capture_fk_and_join_table_pk` (moves). The app gets `tests/test_models.py` with those assertions |
| `test_schemas.py` | 7 | Split by class: `test_aliases_are_snake_case` (`EditPostIn`), `test_from_attributes_converts_orm_objects_without_db` (`Idea`, `Claim`, `ContentPost`), `test_raw_post_parses_from_json_keeping_source_id_as_str`, `test_capture_submit_out_requires_exactly_one_outcome`, `test_invalid_status_rejected` move; the profile and business cases stay |
| `test_serialization_roundtrip.py` | 2 | The generic round trip is split by class list; `test_core_models_round_trip` (`ContentPostOut`) moves |
| `business_support.py` | helper | Imports `ContentPost` to delete posts before a business. After the move it cannot. **Risk (check in task 15):** whether a plain `DELETE` of a business cascades cleanly past `content_posts.idea_id -> ideas.id` (no `ondelete`). If it does, the helper only drops the line; if not, the app's helper deletes posts first and the base's helper is used only for businesses that have none |

Everything else in the base suite is untouched. Section 9 gives the expected counts. The `test_schemas` and `test_models` rows are
read from test names and the words each body mentions (`.local/lb-basetests-detail.txt`); a body that also covers a staying class is
split in the task, and that is reported by name.

## 4. What stays, and why

| Item | Why it stays |
|---|---|
| Tables `Business`, `BusinessProfile`, `DiscardedCounter`, `Capture`, `CapturePhoto`, `NebiusCallLog`, `ApiToken`, `RateEvent`, `OwnerHandoff`, `PublicRateEvent` | Brief (skeleton tools), and `0001` to `0007` / `0008` create them |
| `origin.py` (155 lines) | Validation of the `Capture` tool whose table stays; `app.py` has handlers for its three errors; `captures.source_type` has a database check with the same three words. **It passes the "only ContentBu" test**: see section 8, D1 |
| `profile_rules.py` | `seed.py` (the base) uses all three functions |
| `style/` (`Industry`, `Network`, `CheckResult`, `CheckContext`, `DeterministicCheck`, `RuleDataField`, `RuleDataError`, loader, `capabilities`) | The industry contract and what every check needs. `Network` has the publishing fields because `DeterministicCheck.check` takes a `Network` (Question 7). `capabilities.py` has 10 readers; only 3 are used by the base itself (`check_languages`, `pack_languages`, `pack_rule_data_fields`); see D3 |
| `PromptTemplate`, `AdvisoryRule` (in `style/types.py`) | Used only by ContentBu's pack; see D4 |
| `checks/` (all), `RuleChecker`, registry, `never_a_price`, `no_private_facts` | Brief and tools |
| `tools/`, `components/nebius.py`, `components/fakes.py` (`ScriptedFake`, `FakeNebiusClient`, `FakeAppCheckGate`, `FakePriceReviewer`; nothing in it is shaped by ContentBu) | Tools |
| `limits.py` (`captures_per_hour`, `generations_per_hour`, `photo_*`), `RATE_KINDS`, `rate_events.kind` check, token labels `mcp`/`extension`/`pwa` | A constraint of a production table fixes them (`0001`) |
| `auth/deps.py` (`PWA_CAPTURE_LIMIT`, `PWA_GENERATION_LIMIT`, `EXTENSION_AUTH`, `EXTENSION_CAPTURE_LIMIT`) | Four one-line instances of the rate-limit factory; the kinds and labels stay (above). See D5 |
| `media/`, `api/uploads.py` (the upload limit) | `capture_photos` stays; `create_app` installs the limit for every app |
| `create_app` exception handlers for photo, origin, language and style-pack errors | Their error classes stay (`media`, `origin`, `capabilities`, `loader`) |
| `config.py` purposes `classification`, `idea`, `llm_review`, `vision`, `generation`; `NEBIUS_VISION_MODEL`; `PHOTO_*`; `RATE_LIMIT_*` | Setting defaults; moving a name would change what an `.env` means. No behaviour change allowed |
| `seed.py`, `token.py`, `timeutil.py`, `logging_redaction.py` | Used by any business |
| `testing/` (`fixtures`, `images`, `nebius_support`, `app_shape`) and `testing/number_oracle.py` | `number_oracle` is imported only by ContentBu tests (4 files) but it is the oracle of the base's `number_coverage` check. See D6 |

## 5. The mixed methods (Requirement 9.5)

| Method | Tables it touches | Destination | Note |
|---|---|---|---|
| `list_posts_citing_capture` | `content_posts` + `claims` (both move) joined by `captures.id` | `ContentRepository` | Not mixed in the table sense after `Claim` moves: it reads only moved tables and filters by a capture id |
| `apply_capture_sources` | writes `captures` (stays) and `content_posts` (moves) **in one transaction** | `ContentRepository`, **whole** | It cannot be split without breaking the transaction. It reads and writes the capture through `self.get_capture` (a base method) and the posts through `_get_post` |
| `get_capture_trust` | reads `captures` only, plus `origin.is_search_query_origin` and `is_own_material` | **stays** in `MemoryRepository` (with `CaptureTrust`) | **Correction to the design and to Requirement 9.5:** it is not mixed. It reads only a staying table. It moves with `origin.py` if D1 is answered "move" |

`attach_capture_to_idea` links a capture (stays) to an idea (moves), but writes only `idea_captures` and reads captures through
`_require_captures`, so it moves whole with the ideas.

## 6. What `claims` does (Question 15)

- **The table `claims`** (created in `0001`) holds one row per claim of a post, with `content_post_id -> content_posts.id`
  (`ondelete CASCADE`) and `source_capture_id -> captures.id`. It stays in the database exactly as it is.
- **The model `Claim`** moves with `ContentPost`, because it has the foreign key and the `claims` / `content_post` relationship pair.
  Its other relationship, `Claim.source -> Capture` (`viewonly`, `lazy="raise_on_sql"`), points at a staying class and works the
  same from the app's module (the repository eager-loads it).
- **The module `claims.py`** resolves a model's raw claims to real captures (drops unknown or search-query ones, marks unverified and
  non-own ones). It moves (3.2). The honesty checks keep `RetainedClaim`, which stays in the base.
- **The honesty guarantee does not move out of the database.** "Every stored claim resolves to a real capture" is the foreign key
  to `captures` (staying table), enforced by the database whatever Python module defines the model.

## 7. SupportBu

Scan of `apps/supportbu/` (backend, tests, scripts, 14 modules) with the same syntax-tree tool, saved in `.local/lb-sb-imports.txt`.

**SupportBu imports no item that moves.** It imports from the base, and all of this stays: `api.app` (`create_app`, `json_error`),
`api.deps.SessionDep`, `api.uploads.UploadLimit`, `auth.deps.PWA_AUTH`, `auth.errors.RateLimitExceeded`, `auth.tokens.TokenRepository`,
`components.fakes`, `components.nebius`, `config`, `limits.AppLimits`, `logging_redaction`, `models` (`Business`, `NebiusCallLog`,
`OwnerHandoff`, `PublicRateEvent`), `plugin`, `repository` (`MemoryRepository`, `BusinessProfileInput`, `NotFoundError`),
`seed.load_business`, `testing.app_shape`, `testing.fixtures`, and `tools.*` (`facts`, `guard`, `handoff`, `normalize`, `prices`,
`public`, `untrusted`). It calls two `MemoryRepository` methods (`get_profile`, `upsert_business_profile`, plus what `load_business`
calls), and none of them is an idea, post or owner-edit method.

So **no item stays in the base only because SupportBu needs it, and SupportBu needs no change** from the move. The five things to
watch, because SupportBu's tests go through them (each is a step of tasks 11 to 16, with SupportBu's suites in the comparison):

1. **`create_app`** installs `UploadLimit`, the exception handlers and `check_photo_store` for every app. They all stay, so
   SupportBu's behaviour is the same. (If D1 were answered "move", the three origin handlers would move to ContentBu's plugin and
   `create_app` would still serve SupportBu unchanged: it never raises those errors.)
2. **The test database** is built by `agentbu.testing.fixtures` with `alembic upgrade head` / `downgrade base` in a subprocess, from
   the migration files, not from the ORM metadata. The six moved tables are still created by `0001` to `0007`, so SupportBu's
   database tests see the same schema. SupportBu's `support_check.py` does the same (it runs `upgrade head` and `downgrade base`).
3. **`env.py` loading installed apps (task 14)** must work in an environment where only SupportBu is installed: then `Base.metadata`
   lacks the six tables, `upgrade` and `downgrade` still work (they read the migration files), and `alembic check` is refused with
   the message the design describes. SupportBu does not call `check`, and no SupportBu file mentions `metadata`, `create_all` or a
   moved table (grep, `.local/lb-sb-alembic.txt`).
4. **`PUBLIC_MODULES`**: `agentbu.claims` leaves it; SupportBu does not import it. The all-apps test (task 17) runs on both apps.
5. **SupportBu's own branch** declares `migrations_dir` and has no table. The branch mechanism of task 14 must accept an app whose
   directory is empty; this is one more case for `test_app_branch`.

After each step of tasks 12 to 16 the SupportBu backend (133) and web (44) suites are run with the others and must stay equal.

## 8. Decisions for the owner

The first column is the question number used in the spec ("Question 2": what else in the base is used by only one app). The
recommendation is what the Inventory above already assumes.

| # | Item | Facts | Recommendation | If the owner answers the other way |
|---|---|---|---|---|
| D1 | `origin.py` (155 lines) | Imported by ContentBu only (11 files); the base uses it in `repository.get_capture_trust` and in 3 handlers of `create_app`. No table references it by code; `captures.source_type` has its own database check. SupportBu does not import it | **Stays**, with the `Capture` tool whose table stays (the brief names `Capture` a skeleton tool and origin is how a capture is validated) | Moves to `contentbu/origin.py` with `get_capture_trust`, `CaptureTrust` and the 3 handlers (about 190 more lines out of the base). Possible without a migration, and SupportBu is unaffected |
| D2 | `claims.py` and `RawClaim` | Imported only by ContentBu (6 files) and one base test. No check uses it | **Moves** (3.2). The design's "stays while checks use them" does not hold: checks use `RetainedClaim` | Stays; then `RawClaim` stays in `schemas.py` |
| D3 | `style/capabilities.py` | 10 readers; the base uses 3. `pack_capture_inputs`, `pack_hard_rules`, `pack_trade_terms`, `pack_first_person_words`, `pack_required_lines`, `resolve_post_languages`, `pack_default_languages` and `InvalidLanguagesError` are used by ContentBu (and `postcheck`) | **Stays whole.** They are the base's reading contract of `industry.py` (every industry may declare them, with defaults), not ContentBu code | Split: the 7 readers and the error move; the `create_app` handler for `InvalidLanguagesError` moves to the plugin |
| D4 | `PromptTemplate`, `AdvisoryRule` | Used only by ContentBu's pack. `jinja2` is a base dependency used only here | **Stays**: a second app with prompts (SupportBu has fixed prompts today) would use `PromptTemplate`. Revisit when it is clear it will not | Moves to `contentbu/`; `jinja2` could then leave the base's dependencies (a change to `pyproject.toml`, which needs the owner's yes) |
| D5 | `PWA_CAPTURE_LIMIT`, `PWA_GENERATION_LIMIT`, `EXTENSION_AUTH`, `EXTENSION_CAPTURE_LIMIT` | Four one-liners used only by ContentBu | **Stay**: the kinds and labels they name are fixed by `0001` | Move to `contentbu/`; no behaviour change, but the base keeps `RATE_KINDS` and the labels anyway |
| D6 | `testing/number_oracle.py` | Used by 4 ContentBu test files and by no base test | **Stays**, and the base's `test_number_coverage_check.py` should use it too (a small test improvement for task 16, not a move) | Moves to `contentbu/tests/` |
| D7 | `Claim` in the brief's "stays" list | The brief says it stays; Question 15 (accepted) says it moves | **Moves** (section 3.1). If it stayed, `content_posts` would have to stay (the foreign key) and a migration would be needed | Not possible without a migration; not recommended |

If no answer is given to D1 to D6, section 3 is the plan.

## 9. How the counts will be compared after the move (task 16)

- **Tests that move whole (keep their names): 18.** `test_claims` 7, `test_repository_smoke` 4, the isolation property 1,
  `test_schemas` 5, `test_serialization_roundtrip` 1.
- **Tests that are split: 4.** `test_captures_and_ideas_are_business_scoped` (its capture half stays as a new base test) and the 3
  edited functions of `test_models` (the moved assertions become 3 tests in the app).
- **New tests: 2 in the base** (`test_captures_are_business_scoped`, the reduced isolation property), plus the guards of task 11.
- **Base:** 399 now, expected 399 - 18 + 2 = **383**, plus the guards of task 11.
- **ContentBu:** 795 now, expected 795 + 18 + 3 = **816**.
- Together: 1194 now, expected 1199 (+2 new base tests, +3 from the `test_models` split). Every difference is listed by test name
  in the task 16 report.
- **Web (306), private capture (415), SupportBu backend (133) and web (44):** unchanged, same names. The known failures are the same
  six.

## 10. Order and risks (for tasks 11 to 16; as run, see section 11)

1. Task 11: metadata baseline and red guards first (they must fail on today's base for the right reason).
2. Task 12: `captions.py`, `postcheck.py` (+ `CheckPack`) and, with D2 at "move", `claims.py` + `RawClaim`: no table involved.
3. Task 13: schemas (232 lines; 14 ContentBu importers plus their tests).
4. Task 14: models, `env.py`, `agentbu.migrate`. The highest-risk step: the metadata snapshot and `test_check_at_0007` prove nothing
   changed. The SupportBu-only environment is tested explicitly (section 7, items 2 and 3).
5. Task 15: `ContentRepository`. The two mixed tests and the helper risk of 3.5.
6. Task 16: the guards go green and the counts are compared.

Nothing is committed and nothing was moved to write this file.

## 11. After the move (Checkpoint 3, 20 Nov 2026)

Run as 11, 12, 13, **15, 14**, 16 (approved: the base's repository imported the six models, so the models could only leave after
the repository split). Nothing committed.

### Counts against section 1, by failure name

| Suite | Baseline (section 1) | Now | Failures now |
|---|---|---|---|
| Base | 398 passed, 1 failed (399) | **369 passed, 1 failed (370)** | `test_public_facts_property.py::test_the_check_agrees_with_the_function` (Hypothesis, same as baseline) |
| ContentBu backend | 792 passed, 3 failed (795) | **850 passed, 3 failed (853)** | `test_d7_...`, `test_private_capture_standalone...`, `test_photo_privacy_property.py::test_k1_privacy_boundary_for_photos` (same three) |
| ContentBu web | 306 | **306** | none |
| Private capture | 412 passed, 3 failed | **411 passed, 4 failed (415)** | H5 both tests, H6 both tests: the known 5000 ms timeouts (task 1 had 4 as well; the count varies with load) |
| SupportBu backend | 133 | **133** | none |
| SupportBu web | 44 | **44** | none |

The web, private-capture and SupportBu suites did not change (Requirement 9.7). No new failure name in any suite.

### Every difference, explained

**Moved from the base to ContentBu, same test names and bodies (42):** `test_claims.py` (7); from `test_repository_smoke.py`
`test_captures_and_ideas_are_business_scoped`, `test_edits_and_logs_scoped_and_post_lookup_isolated`, `test_save_post_atomic_success`,
`test_save_post_rolls_back_everything_on_failure` (4, now in `test_content_repository_smoke.py`); the full
`test_memory_isolation_no_cross_business_leakage` (1); from `test_schemas.py` the 14 `test_json_round_trip` cases of ContentBu's shapes,
`test_aliases_are_snake_case`, `test_from_attributes_converts_orm_objects_without_db`, `test_raw_post_parses_from_json_keeping_source_id_as_str`,
`test_capture_submit_out_requires_exactly_one_outcome`, `test_invalid_status_rejected` (19, now in `test_content_schemas.py`); from
`test_serialization_roundtrip.py` 9 `test_serialization_round_trip` cases and `test_core_models_round_trip` (10, now in
`test_content_serialization_roundtrip.py`); `test_models.py::test_claim_source_capture_fk_and_join_table_pk` (1, now in the app's `test_models.py`).

**New in the base (13):** `test_repository_smoke.py::test_captures_are_business_scoped` (the capture and log half of the mixed test);
a smaller `test_memory_isolation_no_cross_business_leakage` over the base's own tables (captures, discarded counter, call logs);
`test_schemas.py::test_capture_converts_from_an_orm_object_without_db` (the capture half of the ORM test); `test_lean_guards.py` (5);
`test_migrations_lean.py::test_empty_upgrade_matches_baseline` (1); `test_migrate_branches.py` (4, including `test_app_branch` and the
refusal of `alembic check` in a base-only environment). 399 - 42 + 13 = **370**.

**New in ContentBu (16):** `test_lean_move.py` (9: metadata equals the baseline, `alembic check` at the head, check at `0007`, the
models and the five moved modules live in the app); `test_content_schemas.py::test_claim_out_validates_uuid` (the `ClaimOut` half of
`test_retained_claim_validates_uuid`, which stays in the base); four model tests in the app's `test_models.py` (the app's tables are on
the metadata, UUID keys, indexed business keys, the two status checks moved out of the base's `test_check_constraints`);
`test_business_delete_cascade.py` (2). 795 + 42 + 16 = **853**.

### Proofs of task 14 (test database only)

- **Before and after** (`.local/t14-proof-before.txt`, `.local/t14-proof-after.txt`): `downgrade base` and `upgrade head` exit 0,
  `alembic check` "No new upgrade operations detected", 16 tables in the metadata and in the database, **0 differences** from
  `apps/contentbu/backend/tests/data/metadata_baseline.json` and from `agentbu/backend/tests/data/database_baseline.json`. Both
  snapshots were saved in task 11, before anything moved, and were not rewritten.
- In the suites: `test_the_metadata_equals_the_baseline`, `test_alembic_check_reports_no_pending_change_at_the_head`,
  `test_check_at_0007_reports_only_what_0008_adds` (only `owner_handoffs`, `public_rate_events` and `business_profiles.public_info`),
  `test_empty_upgrade_matches_baseline` and `test_the_applied_migrations_are_unchanged` pass.
- No `DROP`, `RENAME` or `stamp` anywhere; no revision file was added (the branch test writes its throwaway revision in a temporary
  folder and downgrades it).

### Corrections to sections 3 to 10

- **The `business_support.py` risk (3.5) is real.** One `DELETE` of a business whose post has a claim fails with
  `fk_claims_source_capture_id_captures`. The base's helper now deletes only the business, which is enough because the base can no
  longer create posts; ContentBu's fixtures keep deleting posts first. `test_business_delete_cascade.py` proves both cases; the
  handover note tells Team A.
- **Section 10, item 4** promised an explicit test of a SupportBu-only environment. It was not run: SupportBu's suite runs in the
  ContentBu environment, where both apps are installed. What is tested is the base-only environment (`alembic check` refused with a
  message; upgrades work) and the two-app environment.
- `CheckPack` moved with `postcheck.py`, as listed; `agentbu.claims` left `PUBLIC_MODULES`.
- One run on this computer reported `test_deploy_config.py::test_the_repository_itself_is_clean` with four `.env` findings. Cause: the
  suite had been started with a bare `pwsh`, which resolved to a Store alias without `git` on its PATH, so the secret scanner fell back
  to walking the folder. Started with `$PSHOME\pwsh.exe`, `git` is found and the test passes. No `.env` was read or changed.
