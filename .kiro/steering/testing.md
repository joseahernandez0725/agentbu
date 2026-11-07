# Testing

## Test tools

- **Python (skeleton/backend):** `pytest` + **Hypothesis** for property-based tests.
- **Web (skeleton/web):** `vitest` + **fast-check** for property-based tests.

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
- **New industry:** creating `apps/<industry>/style/` generates that industry's tests and sample content.

## Tooling

- Kiro uses MCP servers to build and verify: library docs, GitHub, and **Playwright for UI checks**.
- ContentBu is itself an MCP server that Kiro calls during development to test capture end to end.
