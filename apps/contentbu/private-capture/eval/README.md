# The evaluation set (business-data, task 7)

**Every value in this folder is invented.** The merchants, the amounts, the dates, the people and the planted numbers are made up for this
product. **No real brand of a third party is used as a merchant**, and **no real account pattern is used**: planted cards use a prefix no card
network issues, social security numbers have area `000`, phones are in the fictional `555-01xx` range, emails are at `example.com`, and
accounts and routing numbers are strings of leading zeros. Any resemblance of a merchant's name to a real business is an accident.

The only real names in the set are the payment networks the Third_Party_Rule is defined on (`ZELLE`, `VENMO`, `CASH APP`). They are in
the set because the rule has to be measured on them. They are not merchants: code replaces the whole description of such a row with
"customer payment" or "payment to a person".

The labels are the owner's, for **one invented business** (`businessLine` in `set.labels.json`: a small home repair business); a label is a
decision about where the owner of that invented business would put the row, not a fact. The owner reviewed them on 23 Nov.

**The principle of the labels:** "Many rows are not black and white. When the right label depends on the day or on how the owner works,
the label is `mixed`: it stays on the device until the owner sets a percentage or moves one row." So a grocery or a market (the family's or
a quick meal while working), a hotel (a business trip or not), and the home's electric bill and rent (the home can be the business address)
are `mixed`. Places that only sell food (the crew stopped there while working) and fuel (for this business, always the work truck) are
`business`. Food ordered home is `personal`. **The product's rules do not change because of the labels:** its fuel rule still says `mixed`
and its grocery rule still says `personal`; both keep the row on the device, and the report counts the clicks that the difference costs.

## Files

| File | What it holds |
|---|---|
| `set.csv` | About 200 invented bank rows: `Date,Description,Amount`, signed amounts, English and Spanish. |
| `set.labels.json` | For each CSV line (the header is line 1): the hand label (`business`, `personal` or `mixed`), the category and the group (`business`, `personal`, `mixed`, `hard`). One label per merchant, because the owner decides per merchant. |
| `set.planted.json` | Every invented Code_Layer_Item (card, social security number, account, routing number, phone, email, a person's name) and the line it is in. The report searches for each one in every outbound text. |
| `run.ts` | The runner shared by the command line and the real-model page. Pure code. |
| `fakes.ts`, `report.ts`, `cli.ts`, `cli.eval.ts` | The fake models, the text forms of the report, and the command. |

## What `npm run eval` measures

With no owner action, nothing reaches the payload (the strict variant), so "personal rows sent" is 0 by construction and says nothing about the
model. The report measures what the device **suggests**:

1. **Personal rows suggested as business**: the unacceptable number. Per merchant and per row, and by who suggested them (the model or a rule).
2. Business rows suggested as business, left unsure, or called personal or mixed.
3. Mixed rows found, and mixed rows suggested as business.
4. The unsure count, and how many rows code decided (person-to-person, health, universal rules) and how many the model decided.
5. Owner clicks to reach the correct columns: "Confirm suggestions" plus one click per merchant that is wrong or unsure after it.
6. Planted items in any outbound text (the payload before and after "Confirm suggestions", and the cloud summary text), target 0; and the personal
   rows that a blind "Confirm suggestions" would send, with their merchants.

The command fails only when an invariant breaks: a row in the payload with no owner action, a planted item in outbound text, or a payload
row that no suggestion explains. The personal rows in the payload after "Confirm suggestions" are a measurement, not a failure.

## Running it

```
npm run eval
```

This runs a **fake** model that answers each row's hand label, and prints and writes `docs/eval-transactions.json` and
`docs/eval-transactions.md`. **A fake proves the plumbing and the invariants. The report says "plumbing run, no accuracy claim"** and claims
nothing about a real model. To see the worst case, run a model that says `business` for everything, or one that always fails
(set `EVAL_FAKE` to `all-business`, `failing` or `none`, for example `$env:EVAL_FAKE="all-business"; npm run eval` in PowerShell; those
reports go to the git-ignored `.local/`).

The real on-device model only exists in a browser, so its run is a page in `check/` in the owner's desktop Chrome (task 7.3, after the
labels are reviewed).

`npm run eval` goes through vitest because the module has no TypeScript runner and its imports have no file extensions.

## Regenerating the set

From the repository root: `agentbu/backend/.venv/Scripts/python apps/contentbu/private-capture/eval/make_eval_set.py` (on Linux, `.venv/bin/python`).
It is seeded, so it rewrites `set.csv`, `set.labels.json` and `set.planted.json` byte for byte; `git diff` on this folder must stay empty. It also writes a review table to the git-ignored `.local/business-data/`.

## Running the real evaluation again (after run 1)

Run 1 of the real model (23 Nov) is summarized, numbers only, in `docs/eval-transactions-real.md`. The code then changed in four ways (see
`docs/kiro-log.md`): instruction-shaped descriptions are never shown to the model, the owner's salary and refunds coming in are personal by code,
transfers between the owner's accounts are unsure by code, and the insurance rule suggests only plainly business insurance. To measure the effect,
run the real page again in desktop Chrome with the model `available`:

1. `npx vite --port 5192 --strictPort` in `apps/contentbu/private-capture`, then open `http://localhost:5192/check/eval.html` with F12 > Network
   open and **Preserve log** ticked (the full steps are in `check/README.md`, "Steps").
2. Click **Run the evaluation**, wait for "Done", click **Copy report** and paste it in the chat with whether the machine has a dedicated GPU.
3. Compare with run 1:
   - **Personal rows suggested as business**: 14 of 67 before. The two injection rows, the salary and refund rows, and the transfer to savings
     (6 rows) are now decided by code. What is left for the model is the secure online payment, the purchase with tax included, the online shop
     order, the unknown merchant (6 rows) and the two auto insurance rows (which now go to the model). Expect 6 to 8, all by the model.
   - Business rows suggested as business (74 of 96 before), clicks (35 for 97 merchants), model calls (73 before; fewer now, because code decides
     more rows), requests (0) and planted items (0).
