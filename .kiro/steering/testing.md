# Testing

## Test tools

- **Python, base (`agentbu/backend`):** `pytest` + **Hypothesis**. The base suite runs in a venv with only `agentbu`
  installed, which proves the base needs no app.
- **Python, ContentBu (`apps/contentbu/backend`):** `pytest` + **Hypothesis**. Its venv installs the base in editable mode.
  Both suites use the same test database, so run them one after the other.
- **Web (`apps/contentbu/web`) and private capture (`apps/contentbu/private-capture`):** `vitest` + **fast-check** for
  property-based tests.
- **Guards of the base:** the base imports no app, names no app, and names no industry (K9). A second K9 scan covers the
  ContentBu app code. Tests: `agentbu/backend/tests/test_agnostic_base.py`, `apps/contentbu/backend/tests/test_agnostic_app.py`.

## Property-based testing on product invariants

The core safety properties of ContentBu must be verified with property-based tests, not just example tests:

- **Nothing classified as personal ever reaches the idea board.** Every capture is classified
  business-relevant → memory; personal → discarded. The boundary must hold.
- **Every construction promotional post contains the business's license number.** CSLB in California; the industry
  defines the rule and the business supplies the number.
- **No post exceeds its network's length limit.** Each network's format/length constraints are respected.
- **Every claim in a post maps to an existing source.** No invented projects, clients or numbers.

## Hooks that keep tests running

- **Run tests on save.**
- **EN/ES strings check.** Bilingual content must have both languages where required.
- **New industry:** creating `agentbu/industries/<industry>/INDUSTRY.md` builds that industry's two halves and sample
  content, then verifies them (`.kiro/scripts/verify_industry.py`).

## Tooling

- Kiro uses MCP servers to build and verify: library docs, GitHub, and **Playwright for UI checks**.
- ContentBu is itself an MCP server that Kiro calls during development to test capture end to end.
