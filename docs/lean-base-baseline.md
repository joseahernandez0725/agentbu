# lean-base: baseline (task 1)

Taken on 18 Nov 2026, branch `esqueleto`, commit `4e29b1e`, Windows, before any existing file, test or behaviour was changed. The only
files that existed in the working tree besides the commit were the spec (`.kiro/specs/lean-base/`) and, added during the run and **not
read by any existing test**, the new `agentbu/tools/` package, two new checks, a defaulted field in `CheckContext`, one purpose in
`DEFAULT_REASONING_BY_PURPOSE`, one fake, `agentbu.PUBLIC_MODULES` and the new-app templates and scripts. Every later count is compared
to this table.

> **Note (19 Nov):** these counts were taken before tasks 2 to 8 added tests. The reference for tasks 16 and 20, which also covers
> SupportBu's two suites, is section 1 of `docs/lean-base-inventory.md`.

## The four suites

| Suite | Command (output to `.local/baseline-*.txt`) | Passed | Failed | Skipped |
|---|---|---|---|---|
| Base | from `apps/contentbu/backend`, the base's interpreter: `pytest -c agentbu/backend/pyproject.toml --rootdir agentbu/backend agentbu/backend/tests` | **206** | 0 | 0 |
| ContentBu backend | `apps/contentbu/backend`, its venv | **784** | 2 | 0 |
| Web | `apps/contentbu/web`, `npm.cmd test` | **306** (23 files) | 0 | 0 |
| Private capture | `apps/contentbu/private-capture`, `npm.cmd test` | **411** | 4 | 0 |

The ContentBu suite has 786 tests, as the brief says.

**Why the base suite is run from the ContentBu folder.** The settings file sits in `apps/contentbu/backend` and the settings loader looks
in the working directory. Started from `agentbu/backend` the base suite finds no settings: 182 pass, 23 database tests are skipped and
`test_seed.py::test_cli_reports_error_with_nonzero_exit` fails with "missing or invalid settings". That is the environment, not the
code, and it is the same 206 tests. `.env` was never opened.

## Failures, by name (the known Windows failures of the brief)

| Failure | Cause |
|---|---|
| `test_deploy_config.py::test_d7_seeding_the_shipped_unfilled_profile_exits_non_zero_and_names_the_file` (ContentBu) | path separator: the message has `\`, the test looks for `/` |
| `test_private_capture_standalone.py::test_the_folder_type_checks_and_passes_its_tests_when_copied_alone` (ContentBu) | symlinks need a privilege this Windows account lacks (WinError 1314) |
| `h5.property.test.ts`: 2 tests (private capture) | timeouts (5000 ms) |
| `h6.property.test.ts`: 2 tests (private capture) | timeouts (5000 ms) |

No other failure. Nothing was fixed or hidden.

## Hashes and snapshots

SHA-256 of each migration file with line endings normalized to `\n` (the working tree has CRLF, so raw hashes differ per machine):

```
0001_initial.py                          4f3162f28666c5bddfedf3926e55e03c84e293d8f7fa1b1ed6facb84bf3e5ec8
0002_idea_title_summary_failed_checks.py 346bcebe3da15223da5011837236a981daeef85a102de87cf342aa4f61f8b40f
0003_capture_origin_tokens.py            c19deffbbb454d22aa2a8ea6e92c1c9cd4c59924ea67b72526ba59fb9f10ba08
0004_profile_rule_data_post_texts.py     51ca4ab1886282d82fadd59fef3991d40f7d842d2befb5407b51aa9e11e3f982
0005_business_facts_default_languages.py a076eba2358acbd747b2b3e9d5dc05d5ce40815d232791f9e9811e8751a0800c
0006_media.py                            30641ada47c2c088b999f4d4cb0f789bbb6e4df67b945e8a98441c47ea667247
0007_posted_link.py                      ac1df94cb7d60a372cd144fe4ea24c90c6346d07a100d318fc0c6008ac97d1e0
```

- Head of the chain: `0007` (linear).
- ContentBu's OpenAPI snapshot (`apps/contentbu/backend/tests/data/baseline_snapshot.json`): 24 routes, `openapi_paths_hash`
  `63890da06e897c127765602468b76cdc3c3ff951257171ce8fd339e67fcaba45`.
- `git status` at the start: clean apart from the spec folder.
