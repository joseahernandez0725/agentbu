---
inclusion: manual
name: reviewbu
description: What the reviewbu app is, which AgentBu tools it uses and its rules. Use when working on apps/reviewbu/.
---
# reviewbu

ReviewBu drafts a reply to one public review of a small business, using only what the business has made public. It thanks the reviewer, answers what the review asks about the business's services, hours or service area, never gives a price, a discount or anything free, never promises a result, and never repeats private details from the review. The owner reads each draft, edits it if needed and approves it before it is posted; nothing is posted for the owner. It works in English and Spanish.

## Tools it uses

- guard_answer: clears every draft; never a price, never a private value
- public_facts and public_context: the allowlist of what a public reply may say
- the no_offer and never_a_price checks: no offer, no discount, nothing free
- HandoffRepository: the drafts waiting for the owner's approval
- the Nebius client with its daily caps, and its fake for tests
- PWA_AUTH: the owner's token

## Rules

- It imports only the base's public tools (`agentbu.PUBLIC_MODULES`) and names no other app.
- Its own tables go in its own Alembic branch (`reviewbu/migrations/versions/`), never in the base's chain.
- Owner-facing strings exist in English and Spanish.

## What was built (the truth, after the spec's rounds)

- Routes under `/api/reviewbu/businesses/{id}/replies` behind `PWA_AUTH`: list, draft (or the owner's own text), approve, delete.
- Every text goes through `check_reply` (offers, promise phrases, private items, full name, uncovered numbers, then `guard_answer`); a refused text is never stored or shown.
- 10 drafts per business per hour (`PublicLimiter`), 50 waiting, 24 hours (demo) or 30 days retention. The approved text is not stored.
- The review is cleaned with `agentbu.privacy.clean`, goes to the model only in an `untrusted_block`, and is never logged (`events.py` is the only module that logs).
- No exception handler is registered by the app; the model gets no voice samples and no private value.
- The owner page is `web/` (one screen, no Firebase). `docs/reviewbu-handover.md` is the note for Team A; `scripts/real_run.py` is the owner's one run with the real model after the deploy.
