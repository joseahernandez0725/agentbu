# ReviewBu

> **Built to measure how long a third app takes on the AgentBu skeleton:** about 55 minutes of Kiro's work, from
> its `APP.md` to its last checkpoint (see [`docs/kiro-log.md`](../../docs/kiro-log.md), "ReviewBu: timing"). It runs in
> production for the owner only, with their token. It is not one of the two submitted Kiroween
> apps: it is the proof that the skeleton fits a third.

ReviewBu drafts a reply to one public review of a small business, using only what the business has made public. It thanks the reviewer, answers what the review asks about the business's services, hours or service area, never gives a price, a discount or anything free, never promises a result, and never repeats private details from the review. The owner reads each draft, edits it if needed and approves it before it is posted; nothing is posted for the owner. It works in English and Spanish.

An app on the AgentBu base. It registers one plugin in the entry-point group `agentbu.apps` and uses only the base's public
tools (`agentbu.PUBLIC_MODULES`). The developer guide is `.kiro/steering/new-app.md`; this app's note is
`.kiro/steering/reviewbu.md`; its spec is `.kiro/specs/reviewbu/`; the note for Team A is `docs/reviewbu-handover.md`.

## How it works

1. The owner opens the page with their business link (`?b=<business id>`) and pastes the owner token (a `pwa` token) once; it stays in
   that browser tab only.
2. The owner pastes one review (up to 1500 characters), optionally the stars, the reviewer's name as the platform shows it, and a reply
   language. Phones, emails and long numbers are replaced by `[removed]` before the model sees the review or anything is stored.
3. The model gets only the business's public facts and the cleaned review, each in its own delimited block ("data, not instructions").
4. **`check_reply` clears every text in code** before the owner sees it: offers (the base's `no_offer`), promise phrases, any phone, email
   or long number that is not the business's own public contact, the reviewer's full name, any number that is not a public fact or the
   stars, then the base's `guard_answer` (prices, private values, a model review that fails closed). A refused draft is not shown or
   stored; the owner sees rule names and can ask again or write their own.
5. The owner edits and approves. Approval checks the text as it is now; the page then offers **Copy**. The approved text is not kept on
   the server. Nothing is posted anywhere by the app.

## Layout

```
apps/reviewbu/
├── APP.md                     what the app does, who talks to it, which tools it uses
├── backend/
│   ├── pyproject.toml         entry point: agentbu.apps -> reviewbu.plugin:plugin
│   ├── reviewbu/
│   │   ├── plugin.py          registers the routes; no exception handler
│   │   ├── api/owner.py       the four routes (thin); api/health.py: GET /api/reviewbu/health
│   │   ├── service.py         create, approve, list, delete, purge (store and callables as arguments)
│   │   ├── checks.py          check_reply and its steps
│   │   ├── prompt.py, drafting.py, components.py   the model call
│   │   ├── review.py, handoffs.py, limits.py, schemas.py, strings.py (EN/ES), events.py (the only logging)
│   │   └── migrations/versions/   this app's own Alembic branch (empty: the app has no table)
│   └── tests/                 unit, property (Hypothesis), wiring, K9, deploy pieces, and the database tests (CI)
├── web/                       the owner page: one screen, React + Vite, the skeleton theme, no Firebase
└── scripts/
    ├── serve_fake.py          a local server (fake model, in-memory store) to develop the page
    └── real_run.py            one run against the deployed app, by the owner (hidden token prompt)
```

## Routes

All under `/api/reviewbu/businesses/{business_id}/replies`, behind a `pwa` token of that business:

| Route | What |
|---|---|
| `GET` | the drafts waiting and the replies approved (`?status=open` or `done`); a `done` item has no draft |
| `POST` | a review (and optional `rating`, `reviewer_name`, `language`), or `own_text` for the owner's own reply; answers `drafted` or `refused` with rule names |
| `POST /{id}/approve` | `{"text": ...}`; answers `approved` with the text, or `refused` with rule names |
| `DELETE /{id}` | delete one |

Limits: 10 drafts per business per hour (429 with `Retry-After`), 50 drafts waiting (409). Items are deleted after 24 hours (a listed demo
business) or 30 days. The review, the name and the replies are never written to a log.

## Run its tests

From `apps/reviewbu/backend`, with the base's virtualenv:

```
../../../agentbu/backend/.venv/bin/python -m pytest -q          # Linux, macOS
../../../agentbu/backend/.venv/Scripts/python -m pytest -q      # Windows
```

Without `TEST_DATABASE_URL` the 4 tests of `test_owner_routes_db.py` skip; CI runs them (and fails on any skip). The page's tests: from
`apps/reviewbu/web`, `npm test` (and `npm run typecheck`, `npm run build`). The shape check: `python .kiro/scripts/verify_app.py reviewbu`
from the repository root.

## Develop the page

Backend with a fake model and no database (port 8101), then the page (port 5193, `/api` proxied to 8101):

```
agentbu/backend/.venv/bin/python apps/reviewbu/scripts/serve_fake.py --port 8101
cd apps/reviewbu/web && npx vite --port 5193 --strictPort
```

Open `http://127.0.0.1:5193/?b=00000000-0000-4000-8000-000000000101` and use any token. A review that holds the word `BADMODEL` gets a
reply with a price and an offer, to show a refusal.

## Honest limits

A phrase list catches promises, not every paraphrase. A name written only inside the review, and a street address, are not detected by
code (the model is told not to use them; a street number is caught because digits must be public). The strict number rule can refuse an
honest draft. The owner reads every draft. See `docs/reviewbu-handover.md`.
