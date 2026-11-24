# Transactions: hand-over for the architect (business-data)

## Status (24 Nov 2026, end of the business-data spec)

**What was built.** A bank CSV is read on the owner's computer. Code removes private numbers and the names of person-to-person payments, and
decides what is obvious (health, the owner's home loan, salary and refunds in, own-account transfers, text that reads like an instruction). The
on-device model (Gemini Nano in desktop Chrome) only **suggests**; only the owner's rules put a row in "Goes to the cloud". The owner sets a
percentage for mixed bills. Optional, each behind its own consent: a cloud summary of the business column (Gemini) and **Send to my business**
(`POST /api/transactions`, replace-not-add by Row_Key, the base re-checks every row). Also: an invented example year of Demo Home Repairs, its
seed file, a hosted page, English and Spanish, the evaluation tools, the manual check. The last rule added (24 Nov) is the home loan one
(requirement 6.15), from the owner's check of the published page.

**Evaluation figures, and what they do and do not show.** Real model, `eval/set.csv` (**205 invented rows, 97 merchants**, labelled by the
owner), **the owner's laptop, Chrome 157, Linux**, **Gemini Nano**, **one run each**: personal rows suggested as business 14 of 67 (run 1) and
8 of 67 (run 2, after the fixes); business rows suggested as business 74 of 96 in both; owner clicks 35 then 30; median 5.8 s then 5.6 s per
merchant; 0 requests, 0 planted items in outbound text, 0 rows in the payload without an owner action in both. Limits: one machine, one run
each, the rules were tuned on that same set (run 2 is not an independent test), Gemini Nano exists only in desktop Chrome, and a model answer
is not stable across days and files (the home loan row was suggested as business in the owner's check of the published page although the
two runs did not suggest it). **The real model was not re-run after the home loan rule.** The fake-model report
(`docs/eval-transactions.md`) is a plumbing run and makes no accuracy claim; 24 Nov: 0 personal rows suggested, invariants ok, 53 rows decided
by code. The full tables: `apps/contentbu/private-capture/docs/eval-transactions-real.md`.

**What is in production, and when** (the architect's facts: deploy 2, 24 Nov). Migration `0009` is applied in Neon. Revision
`contentbu-api-00010-reh` serves `POST /api/transactions`. The transactions page is published at
`https://contentbu.web.app/private-capture/transactions.html`. The owner checked it in his Chrome with the real model and the production App
Check: classification on the device, Confirm suggestions and the cloud summary (three sentences, totals checked) worked. **The demo-year seed
was not run in production**, because nothing reads the table yet. `main` equals `business-data` as of that deploy; the home loan rule
(24 Nov, after the deploy) is **not in production** until the next release (the `hosting` step publishes the page's code).

**What was cut.** Task 9 (money facts: the computation, the read route, the table, properties B9 and B8b) and task 10 (the cloud explanation) by
the owner's decision. Task 13 (retract what was sent) is out of scope. So nothing reads the stored rows back, and there is no way to delete
what was sent.

**What stays open.**
1. **Question 19.** The Row_Key is a plain hash of the original amount, date, direction, cleaned text and a counter. Someone with the database can
   test guesses against it and confirm a mixed bill's original amount, and from it the percentage. A key with a device secret would hide this
   but would count one file twice after a cleared browser or on a second computer.
2. **The code layer cannot catch a name or an address inside an ordinary description.** It removes numbers, emails, phones and accounts, and
   person-to-person payments.
3. **The device model almost never answers mixed.** The owner sets mixed bills himself (16 merchants in the evaluation set).
4. **Task 8.5, the live send check, was not done**: nobody sent rows to the base from the page and replaced one after a new percentage. The route
   and the replace-not-add rule are covered by tests only.
5. **The suggestions are not accurate** (8 of 67 personal rows still suggested as business in run 2); that is why they wait for the owner.

The sections below were written on 23 Nov, before the production deploy. Steps 1 and 2 were done by the architect on 24 Nov; Step 3 (the seed)
was not.

## What exists, and what does not (as of 23 Nov)

| | State |
|---|---|
| Migration `0009_transactions` (one new table `transactions`, additive) | Written, tested, **not applied to production** |
| `POST /api/transactions` (token label `extension`, at most 500 rows, replace-not-add by Row_Key) | Written and tested; goes live with the next release |
| The demo year of Demo Home Repairs (`agentbu/industries/construction/businesses/demo-home-repairs/transactions.csv`, 216 business rows, 2025) and the seed that loads it | Written and tested, **not loaded in production** |
| The module's example year (the same year plus personal and mixed rows, 414 rows) | In `apps/contentbu/private-capture`, used locally |
| A route that **reads** transactions back, and the money facts | **Not built** (the money-facts task was cut). Nothing in production reads this table. |
| The transactions page in the hosted build | **Included** since the hosted-demo change: `/private-capture/transactions.html`, a second page of the same production build. It goes live with the `hosting` step of a release (Step 2). It needs no migration and no route. |
| A way to delete what was sent | Not built (spec task 13 is optional) |

**Consequence to weigh before step 3.** Loading the demo year in production changes nothing a judge can see: no route or page reads
it back. The hosted transactions page works from its own example year in the browser and needs neither the migration nor the seed. The
migration is needed only for the route `POST /api/transactions` (a judge has no token, so nothing is sent from the demo); the seed is
optional until something reads the table. Loading it later is the same command.

## Before you start

- The working tree is committed (the image tag is the git short sha; `-dirty` means uncommitted changes).
- The owner's default gcloud project is another product's production. **Every cloud command below passes `--project contentbu-73210`**
  and nothing changes the default project.
- Take the one manual snapshot Neon's free plan allows (console, branch `production`) before the migration. The migration only adds a table,
  but the snapshot costs a minute.

## Step 1. The migration and a candidate revision (no traffic)

```
deploy/release.sh candidate
```

This runs preflight (secrets scan, config check, the ContentBu suite), builds the image, runs the migration job (`alembic upgrade head`, which
applies `0009`), deploys a revision with **no traffic** tagged `candidate`, and checks it. The old revision keeps serving. The migration only
adds a table, so the old revision works with the new schema while this runs. Every `gcloud` call inside the script carries
`--project contentbu-73210`.

Check the migration job (read only):

```
gcloud run jobs executions list --job contentbu-migrate --project contentbu-73210 --region us-west1 --limit 1
```

The last execution must show success. If it failed, nothing was promoted: read its log
(`gcloud run jobs executions logs read <execution> --project contentbu-73210 --region us-west1`), and stop.

## Step 2. Promote

```
deploy/release.sh promote hosting smoke
```

`promote` sends 100% of traffic to the candidate; `hosting` builds the static sites (it needs the owner's two production config files, see
`deploy/README.md`), checks them with `deploy/check_static.py` and runs `firebase deploy --only hosting --project contentbu-73210`, which is
what publishes `/private-capture/transactions.html`; `smoke` runs `deploy/smoke_check.py` against `https://contentbu.web.app` and now also
checks that page (200, the transactions page and not the capture page, `no-cache`, and the security headers). The `hosting` step does not
depend on the migration: if you want the demo page up first, `deploy/release.sh hosting smoke` alone is enough.

Roll back (traffic only; the table stays, it is harmless):

```
gcloud run services update-traffic contentbu-api --to-revisions <previous revision>=100 --region us-west1 --project contentbu-73210
```

The previous revision name is in `.local/release/previous-revision`.

## Step 3. Seed the demo year (optional; see the note above)

From `apps/contentbu/backend`, at the same commit, with the production URL typed at the prompt for this command only (it is never printed or
written to a file). It is a database command, not a cloud command; the seed prints no description and no amount.

```
read -rs DATABASE_URL && export DATABASE_URL
export AGENTBU_ENV_FILE=/dev/null NEBIUS_API_KEY=not-used-by-the-seed
.venv/bin/python -m agentbu.seed --industry construction --business demo-home-repairs
unset DATABASE_URL AGENTBU_ENV_FILE NEBIUS_API_KEY
```

Expected output, the first time: `updated construction/demo-home-repairs (Demo Home Repairs) id=<id> transactions: stored=216 replaced=0
unchanged=0` (`updated`, not `created`, because the business already exists). Run it again and it must say `stored=0 replaced=0
unchanged=216`: that is the check that the rows are there and that the seed is idempotent. The seed refuses the whole file, before writing
anything, if a row has a bad date, amount, key or category, or a description that still holds a card, an account number, an email or a
phone. It also re-saves the business profile as the other seeds do.

The `transactions` table must exist first (step 1). The image does not carry `businesses/` folders (`.dockerignore`), which is why this runs
from a machine with the repository and not in Cloud Run.

To take the demo year out again there is no command. If it must go, delete that business's rows in the Neon console:
`DELETE FROM transactions WHERE business_id = '<id the seed printed>';` (rows of this table only).

## What to know about the data

- **Every merchant, person, number and email in the example is invented.** No real brand or store name appears (a test in ContentBu's suite
  scans both files against a list of common marks; it is a guard against a slip, not proof that no name coincides with a real business).
- **Seed file and example cannot drift.** A test in `apps/contentbu/backend/tests/test_transactions_drift.py` rebuilds the seed rows from the
  module's example (cleaning, ordinals, Row_Keys) and compares them with the file, line by line. The module's own test
  (`tests/tx-example.test.ts`) computes the Row_Keys in TypeScript and compares them with the same file.
- **The year is 2025**, not a rolling year, so no row is ever in the future for the base's date check.
- **Question 19 is still open.** The Row_Key is a plain hash of the original amount. Someone with the database can test guesses against it
  and confirm a mixed bill's original amount. The README of the module says so next to the diagram.

## Verification done locally (the architect re-runs it)

See the entry in `docs/kiro-log.md` for the commands and counts. None of it touched production, the owner's ports (8001, 5174, 5175, 5191)
or a real bank file.
