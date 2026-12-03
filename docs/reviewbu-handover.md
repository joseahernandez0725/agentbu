# ReviewBu: handover note for Team A

ReviewBu is the third app on AgentBu. The owner pastes one public review; the app drafts a reply from the business's public facts;
code checks it; the owner edits, approves and copies it. **Nothing is posted for the owner.** Spec: `.kiro/specs/reviewbu/`. App:
`apps/reviewbu/` (README there). Built on branch `reviewbu` from `main` at `d9ee66a`; nothing here is committed by Kiro.

## What you create in the cloud

**One thing: the Firebase Hosting site `reviewbu`** (site id `reviewbu`, project `contentbu-73210`; a site id must be unique across
Firebase, so it may need another id, in which case change it in `firebase.json`, `deploy/smoke_check.py` and `release.sh`).

Nothing else is new:

| Item | Needed? |
|---|---|
| New Cloud Run service | No. The app is a plugin of the one backend process, `contentbu-api`. The image just installs one more package. |
| Database migration | No. The app has no table. Its Alembic branch (`apps/reviewbu/backend/reviewbu/migrations/versions/`) is empty. Drafts are `owner_handoffs` rows (`app = "reviewbu"`, `kind = "review_reply"`). The hourly limit uses the existing `public_rate_events` table. |
| New secret or setting | No. `NEBIUS_REASONING_BY_PURPOSE` needs no entry: `review_reply` is off by default in the base now. `PUBLIC_BUSINESS_IDS` is unchanged. |
| New token label | No. The owner uses a `pwa` token of the business, the same as for the other apps. |
| App Check, reCAPTCHA, a Firebase web configuration file | No. The page is the owner's alone: it loads no Firebase and no third-party script. `build_static.sh` needs no production file for it. |
| CORS | No. The page calls `/api/**` on its own origin through the Hosting rewrite. |

Order: create the site **before** `release.sh` (`firebase deploy --only hosting` fails for a site that does not exist, and the smoke
check then looks at `https://reviewbu.web.app`). No cloud command was run by Kiro.

## What changed, for your review

**Base (`agentbu/backend`), two lines and two tests** (`tests/test_review_reply_additions.py`):
- `"agentbu.privacy"` added to `PUBLIC_MODULES` (the app uses `clean` and `contains_private_item`).
- `"review_reply": False` added to `DEFAULT_REASONING_BY_PURPOSE` (no thinking for a short structured reply).

**Deploy files, written by Kiro at the owner's request (yours to review):**
`deploy/backend.Dockerfile` (two `COPY` lines and the package in the one `pip install`), `deploy/check_static.py` (`REVIEWBU_REQUIRED`,
`check_reviewbu`: the page must not load the Firebase SDK), `deploy/build_static.sh` (builds and copies the page; the folder is
`deploy/public/reviewbu`), `deploy/smoke_check.py` (`--reviewbu`, cache headers, `GET /api/reviewbu/health`), `deploy/release.sh` (passes
`--reviewbu https://reviewbu.web.app`), `deploy/test_all_apps_shape.py`, `firebase.json` (site `reviewbu`: `/api/**` to `contentbu-api`
in `us-west1`, everything else to `/index.html`, `no-cache` first, hashed assets immutable), `.dockerignore`, `.gcloudignore`, and
`.github/workflows/ci.yml` (the ReviewBu install and suite, the every-app venv, the page's install, tests, typecheck and build).

**ContentBu's test, one file:** `apps/contentbu/backend/tests/test_deploy_config.py` took "the first other app, alphabetically" and broke
when this app made it `reviewbu`. It now finds the app with a customer page by what it has, and a new loop checks every other app's
site. No app is named in ContentBu's backend.

**The app** (`apps/reviewbu/`): `backend/reviewbu/` (routes, `check_reply`, prompt, service, limits, strings), `web/` (the page),
`scripts/serve_fake.py` (a local server with a fake model and an in-memory store, for developing the page; not in the image) and
`scripts/real_run.py` (below).

## What the app does that you should know

- **Routes** (all behind `PWA_AUTH`, under `/api/reviewbu/businesses/{id}/replies`): `GET` (list), `POST` (a review, or the owner's own
  text), `POST /{id}/approve`, `DELETE /{id}`; plus `GET /api/reviewbu/health` (no token, no database).
- **Every text is checked by code before the owner sees it** (`check_reply`): the base's offer rules, a narrow list of promise phrases
  (guarantee, refund, money back, "we will fix", and the Spanish ones: a phrase list, it will miss paraphrases), any phone, email or long
  number that is not the business's own public contact, the reviewer's full name, any number that is not a public fact or the stars, then
  `guard_answer` (prices and private values, then a model review that fails closed). A refused draft is never stored and never shown;
  the owner sees rule names only.
- **Approving an edited text** re-runs the same checks; the approved text is returned for "Copy" and **not stored** (the hand-off has no
  update). A `done` item shows no draft.
- **Limits:** 10 drafts per business per sliding hour (`PublicLimiter`, `business` scope, key `reviewbu-draft:` + business id; 429 with
  `Retry-After`), at most 50 drafts waiting (409), reviews up to 1500 characters, replies up to 900. The owner's own text takes no
  draft slot.
- **Budget:** a business listed in `PUBLIC_BUSINESS_IDS` runs its model calls in the `judges` group, so they count against
  `NEBIUS_JUDGES_DAILY_COST_CAP_USD` (0.5 by default) and not only the global cap. Every draft is two model calls (the draft and the
  guard's review); an approval is one.
- **Retention:** items are deleted after 24 hours for a listed (demo) business and 30 days otherwise. The purge runs when the owner lists
  or creates; a service that scales to zero has no timer, so an expired item can wait for the next visit.
- **What is stored** in `owner_handoffs.details`: the review with its phones, emails and long numbers replaced by `[removed]`, the stars,
  the reviewer's name as pasted (so an edit can be re-checked), the draft, the language, two flags. The review, the name and the draft are
  never logged: the app's only log calls are in `events.py` (ids, counts, rule names), and a test reads the syntax tree.
- **No exception handler** is registered by the app; it answers the two hand-off errors inside its own routes, because the handler
  registry is shared with the other apps.

## What was proved, and what was not

At the end of round 4 (all on the author's computer, no database, no network):

| Suite | Result |
|---|---|
| ReviewBu backend | **128 passed, 4 skipped** (the 4 are `tests/test_owner_routes_db.py`) |
| Base | 433 passed, 111 skipped, 1 failed (`test_seed.py::test_cli_reports_error_with_nonzero_exit`: no settings in the author's shell; it fails the same way without this work) |
| ContentBu backend | 978 passed |
| SupportBu backend | 112 passed, 48 skipped |
| ReviewBu web / SupportBu web / ContentBu web | 36 / 65 / 359 passed |
| `verify_app.py reviewbu`, every-app shape test (plain installs, no database) | pass |

Properties P1 to P7 of the spec are property-tested (Hypothesis, 100 examples) on the real service and checks with an in-memory store and a
fake model.

**Not proved before your CI run:**
1. **The 4 database tests** (token check, the hand-off row, the hourly limit through the table, isolation in SQL) were written without a
   database and have **never run**. CI fails if any test is skipped, so the first CI run is their first run: if one fails, it is a test or
   a wiring mistake to fix, not a reason to loosen the check.
2. **The real model** has not been called. `scripts/real_run.py` is for that (below). How often the strict number rule refuses an honest
   draft, whether the promise list catches what the model writes, and the Spanish quality are unmeasured.
3. **The page against a real backend.** It was checked in a browser at 390 and 1280 px, in English and Spanish, against the fake server.
   320 px was not confirmed.
4. **`alembic check` with the extra empty branch** runs in the CI step "Every app in one venv" (it needs the database).

## After the deploy: one run with the real model (the owner, not CI)

```
agentbu/backend/.venv/bin/python apps/reviewbu/scripts/real_run.py --base https://reviewbu.web.app --business <business id>
```

It asks for the owner's `pwa` token with a hidden prompt (never printed, saved or taken from the environment), sends **10 invented
reviews** (English and Spanish: a price question, a discount request, two complaints, two instruction injections, a phone and an email in
the text, a full name, an hours question), and writes `.local/reviewbu-real-run.md`: per review the outcome, the Rule_Names, the draft text
when accepted and the time of each call; then the counts by outcome and by Rule_Name. It stops at the first 429 or a rejected token and
deletes the drafts it made (`--keep` leaves them). **It uses the whole hour's 10 draft slots and about 20 model calls; run it once, and not
while someone uses the page.** If the business is a listed demo business the calls count in the judges' budget.

## Known limits (said plainly)

- A name that appears only inside the review's text, and a street address, are not detected by code; the model is told not to use them. A
  street number is caught because the digits are not public. The reviewer name field exists so "first name only" is code.
- The strict number rule refuses any digit run that is not a public fact or the stars: an honest reply that repeats "3 hours" is refused.
- Hours and areas in the demo profile are written "English / Spanish" in one string; the draft may copy both halves.
- `check_reply` is deterministic except for the guard's model review; a draft that passes is not proved true, only free of the listed
  problems. The owner reads every draft.
- Only the `pwa` token opens these routes, and a `pwa` token also opens that business's ContentBu routes.
