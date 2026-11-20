---
inclusion: manual
name: contentbu
description: What the contentbu app is, which AgentBu tools it uses and its rules. Use when working on apps/contentbu/.
---
# contentbu

ContentBu is an AI ghostwriter for small businesses. It captures what the owner already researches (in ChatGPT or Claude, in a
browser, in photos) and turns it into educational posts for the owner's customers, in the owner's voice. Every claim links to its
source; nothing is invented. It never publishes: the owner copies the post and posts it ("Copy & open"). It works in English and
Spanish.

ContentBu came first. The base was extracted from it, and the new-app hook's skeleton was extracted from it later, so this note and
the app's shape were added afterwards to bring it into the same shape as every app the hook builds.

## Tools it uses

- `Capture` and the origin tools (`agentbu.origin`): where a capture came from, verified or not, the size limits
- `MemoryRepository`: the base's business-scoped data access; `ContentRepository` extends it with ideas and posts
- `RuleChecker`, `NonEmptyTextCheck` and the style-pack types: the deterministic checks and the industry's hard and advisory rules
- `pack_*` capability readers (`agentbu.style.capabilities`) and the style loader: the industry half and the pack half
- `PWA_AUTH`, `EXTENSION_AUTH` and the token scopes: the owner's tokens, rate limits and the daily cost cap
- the Nebius client with its fake for tests, and the photo sanitizer and store

## Rules

- It imports only the base's public tools (`agentbu.PUBLIC_MODULES`) and names no other app.
- Its own tables go in its own Alembic branch (`contentbu/migrations/versions/`). The six tables it owns (`ideas`, `idea_captures`, `content_posts`, `claims`, `advisory_flags`, `owner_edits`) were
  created by revisions `0001` to `0008` of the base's chain, before the app had a branch; those revisions stay where they are.
- Owner-facing strings exist in English and Spanish.
- Honesty rules: every claim links to a captured source, no invented projects, clients or numbers, no AI-generated images.
