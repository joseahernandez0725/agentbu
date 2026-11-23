# Design Document — business-data

## Overview

The owner uploads a bank CSV in the private-capture module. Code removes private numbers, a model **on the device** labels each
merchant, the owner sees two columns and approves, and only business rows go to the base. The base stores them, computes **money facts**
by code and marks them private. The owner reads them as a table. No cloud model is asked anything (the cloud explanation was cut, Question 7).

Six rules drive every decision:

- **The model is never the only guard.** The Code_Layer and the Third_Party_Rule run before any model and cannot be switched off.
  The owner's approval runs after it. A wrong label costs a visible row in the wrong column, not a leak.
- **Only the device classifies.** Classification builds `deviceOnlyModel` and nothing else (structural, as in hybrid-capture). With no
  model, simple rules and the owner decide. One order everywhere (the **Decision_Order**): the owner's merchant rule, then the model, then
  the basic rules, then `unsure`. A model failure decides nothing and never gives `business`.
- **Only what is shown is sent.** The payload is built from the Cloud_Column at the click by one pure function, with a fixed list of
  fields. Rules, reasons, labels, percentages and raw text have no path into it.
- **Money is never a float.** Cents are integers in the browser; `Decimal` and `Numeric(14,2)` in the base; strings on the wire.
- **Numbers come from code.** Money facts are computed in the base and shown as a table.
- **Private means private.** A money fact has a visibility; money facts are not claims, and their amounts can be listed in the check context
  so the existing checks refuse them in a public text.

## Where the code lives (decision of 22 Nov 2026)

**The Router lives inside the private-capture module** (`apps/contentbu/private-capture/`). That module must keep working when it is copied
alone to its own repository, so it imports nothing from the base or from any app, reads no file outside its folder, and talks to the base
only over HTTP with the owner's token. The **base adds no part of the Router**: it adds the route that stores business rows
(`POST /api/transactions`, task 8), the money facts and the route that reads them (`GET /api/money-facts`, task 9), and the seed of the demo
year. Anything the base must also know (the code-layer rule, the category list, the Row_Key formula) is **written twice** and kept equal by drift
tests that run in ContentBu's suite (which is allowed to see both).

## Facts about the existing code (read on 17 Nov 2026, re-read on 22 Nov 2026 after lean-base)

| Area | What exists | What it means here |
|---|---|---|
| Model factories | `src/firebase/models.ts` is the only file that calls `getGenerativeModel`; `deviceOnlyModel(ai, {systemInstruction, responseConstraint?})` already passes any `responseConstraint`; `hybridModel` is `PREFER_ON_DEVICE`. | The classifier needs no new factory. **No cloud factory is added** (Question 7 cut), so the exports stay `["deviceOnlyModel","hybridModel"]`. |
| Guard tests | `tests/guards.test.ts` pins `models.ts` exports, `hybridModel` callers to `models.ts` and `summarizer.ts`, App Check importers, lazy Firebase, `device.ts` has no `hybridModel`. | Only the new device port needs a guard line (it must use `deviceOnlyModel` and nothing cloud-capable). |
| Device port | `DeviceModelPort` has `state()`, `classify(userTurn)`, `download()`. The system instruction and constraint are fixed inside `createFirebaseDevice` (`src/firebase/device.ts`). It rejects any answer whose `inferenceSource` is not `on_device`. | A second port (`TransactionModelPort`) with its own instruction and schema, same checks. |
| Verdict parser | `parseVerdict` accepts exactly `business` or `personal`. Only the **enum** was proven on the device. | A new strict parser for `{verdict, reason, category}`; the object schema is checked first (Requirement 2, task 3.1). |
| No-network test | `tests/no-network.property.test.ts` (H8): mocks the Firebase modules, runs `check()`, asserts `SpyNetwork` saw nothing and App Check was never loaded. | Same pattern for the transactions path (B8a). |
| App Check | `lazy.ts`: `getFirebase` (device only, no App Check); `getCloudFirebase` activates App Check first. | The transactions path never calls either cloud function. |
| Storage | `StoragePort` is sync `get/set/remove`; `settings.ts` keys `pc.backend`, `pc.token`. | New keys `pc.tx.*` (mapping, rules, receipt). |
| Send | `src/send/client.ts` and `src/send/payload.ts`: one POST, `Authorization: Bearer`, `credentials: "omit"`, `referrerPolicy: "no-referrer"`, status-to-sentence mapping, never shows a body. | Same pattern for `POST /api/transactions` and the money-facts read. |
| Strings | `strings.ts` has `CoreStrings`, English only; Spanish is in the PWA's tables; the page is English only. | See Question 2: page-level Spanish table. |
| Check page | `check/` has `index.html`, `check.ts` and `README.md` (the hybrid-capture real-model check). | Task 3.1 adds a transactions section there. |
| Guards on names | The app K9 scan (`test_agnostic_app.py`) bans `"construction"`, `CSLB`, `Instagram`, `Facebook`, `contractor`, `Master of the Fixes` in the module's non-test code. | Say "home repairs". Fixtures under `tests/` are exempt. |
| Where ContentBu's code is now | After lean-base, ContentBu's captures, ideas, posts, claims and routes live in `apps/contentbu/backend/contentbu/` (`claims.py`, `api/routes.py`, `models.py`, `repository.py`, ...). The base (`agentbu/backend/agentbu/`) holds the skeleton: `models.py` (businesses, profiles, captures, tokens, rate events, hand-offs), `repository.py`, `auth/`, `checks/`, `tools/`, `api/app.py`, `seed.py`, `plugin.py`. `RetainedClaim` is still a base schema (`agentbu/schemas.py`). | The base's own tests use only the base; ContentBu's suite holds the route registry and the drift tests. |
| Base routes | `create_app` (`agentbu/api/app.py`) adds handlers and middleware and calls `plugin.register(app, ctx)`; routes come from the app plugins. It has no router of its own. `auth/deps.py` already has `EXTENSION_AUTH = require_token("extension")` and `EXTENSION_CAPTURE_LIMIT = rate_limit("capture", EXTENSION_AUTH)`. | A small base router included by `create_app`, using those two instances. No new auth code. |
| Tokens | Labels are `mcp`, `extension`, `pwa` (check constraint `label_valid`). Rate kinds are `capture`, `generation` (`kind_valid`). | No new label and no new rate kind (Question 1). |
| Migrations | `0001` to `0008` in `agentbu/backend/alembic/versions/`; latest `0008_owner_handoffs_public_access.py` (tables `owner_handoffs`, `public_rate_events`, column `business_profiles.public_info`). ContentBu has its own `migrations/versions/` folder, empty. | New `0009_transactions.py`, `down_revision = "0008"`, in the base's chain (one head). |
| Lean guard | `tests/test_lean_guards.py` lists the skeleton tables the base may hold (it already lists `owner_handoffs` "revision 0008"). | Add `transactions` "revision 0009" on purpose, with a comment. |
| Public tools | `agentbu/tools/`: `facts.py` (**public versus private facts of the profile**: `public_facts`, `private_values`, `find_leaks`, `PUBLIC_PROFILE_FIELDS`), `guard.py` (`guard_answer`), `untrusted.py` (`untrusted_block`), `handoff.py`, `public.py` (`public_router`, public gates), `prices.py`, `normalize.py`, `app_check.py`. | **The name `facts` is taken.** The new concept is called **money facts** (`agentbu/money_facts.py`). `normalize` and the `private_values` shape are reused. |
| Number and private checks | `checks/number_coverage.py` accepts a number only if a **verified** claim holds it; `checks/no_private_facts.py` (`NoPrivateFactsCheck`) refuses a text holding a value in `CheckContext.private_values` (field name to values, at least 4 characters, matched on normalized text). | Money facts stay out of claims; `money_private_values` gives them the `private_values` shape so the existing check can refuse them (Requirement 13.7). |
| Seed | `seed.py`: `SeedFile` with `extra="forbid"` for `profile.json`. CLI `python -m agentbu.seed --industry X --business Y`. | A second file, `transactions.csv`, read by the same command. |
| Demo business | `agentbu/industries/construction/businesses/demo-home-repairs/profile.json` exists (fictional). | The invented year goes next to it. |
| CORS | Middleware only when `CORS_ALLOWED_ORIGINS` is set; methods `GET, POST, PUT`; headers `Authorization, Content-Type`. | POST and GET need no change. DELETE would (optional task). |
| SupportBu | `apps/supportbu/` exists (backend, web, owner page); it has its own routes under `/api/supportbu/`. | Not touched. The base's new routes are `/api/transactions` and `/api/money-facts`, which no app owns. |
| Stack | firebase 13.3.0, vitest 5.1.0, fast-check 4.10.2, jsdom 31.0.0, TypeScript 7.0.2, Vite 8.3.6. Python 3.14, FastAPI, SQLAlchemy 2, Hypothesis. No CSV library. | Parser written in the module. |

## Architecture

```mermaid
flowchart LR
    subgraph Browser["Owner's browser (desktop Chrome)"]
        CSV["CSV file (memory only)"]
        subgraph Module["apps/contentbu/private-capture (the Router lives here)"]
            INT["intake: parse + mapping + Row_Key"]
            CODE["code layer + third-party rule + merchant key"]
            CLS["classifier: merchant rule, then device model, then basic rules, then unsure"]
            COL["two columns + corrections + percentage"]
            PAY["payload: Cloud_Column rows only"]
            RULES[("device storage: mapping, rules, receipt")]
        end
        DM["Device_Model (ONLY_ON_DEVICE)"]
    end
    BASE["Base: POST /api/transactions, GET /api/money-facts"]
    DB[("transactions table")]
    MF["money_facts.py: computed by code, visibility"]
    CSV --> INT --> CODE --> CLS
    CLS --> DM
    CLS <--> RULES
    CLS --> COL <--> RULES
    COL -- "owner clicks Send" --> PAY --> BASE --> DB --> MF
    MF -- "GET /api/money-facts (owner clicks Show my numbers)" --> Module
```

Only the send and the read of the money facts leave or enter the computer. Descriptions, labels, reasons, rules and the raw file never leave it.

### The row pipeline

```mermaid
flowchart TD
    A["parsed row: date, cents, raw description"] --> B["Code_Layer: remove SSN, cards, accounts, phones, emails"]
    B --> C{"person-to-person?"}
    C -- "yes" --> D["Third_Party_Rule: 'customer payment' / 'payment to a person'"]
    C -- "no" --> E["Cleaned_Description"]
    D --> E
    E --> F["Merchant_Key + direction"]
    F --> G{"1. Merchant_Rule?"}
    G -- "yes" --> L["label from rule (source: merchant-rule)"]
    G -- "no" --> H{"2. Device_Model available and started?"}
    H -- "yes" --> I["device classifies, strict parse"]
    I -- "answer ok" --> L2["label (source: device-model)"]
    I -- "failure: decides nothing" --> J
    H -- "no" --> J{"3. Basic_Rules decide?"}
    J -- "yes" --> L3["label (source: basic-rules)"]
    J -- "no" --> U["4. unsure"]
    L --> K{"column"}
    L2 --> K
    L3 --> K
    U --> K
    K -- "business, or mixed with percentage" --> CC["Cloud_Column"]
    K -- "personal, unsure, mixed without percentage" --> SC["Stays_Column"]
```

The original text is read only at the top; every later box takes the Cleaned_Description. A scan test enforces that no function after `B`
accepts the raw string (a branded type, below). The failure arrow is the whole story of a model failure: it adds no label, and a failure that no
basic rule decides ends in `unsure`.

## The module: new folders

```
apps/contentbu/private-capture/
├── src/
│   └── transactions/
│       ├── types.ts            # Cents, Label, Direction, TxnRow, MerchantRule, OutboundRow, Receipt
│       ├── money.ts            # parseAmountToCents, formatCents, shareCents (integers only)
│       ├── csv/parse.ts        # RFC 4180-style parser, delimiter detection, limits
│       ├── csv/mapping.ts      # header guess (EN/ES), signature, validation, save/load
│       ├── csv/dates.ts        # three formats -> YYYY-MM-DD
│       ├── codeLayer.ts        # clean(raw): { cleaned, removed: Counts }, branded Cleaned type
│       ├── thirdParty.ts       # person-to-person patterns -> generic text
│       ├── merchantKey.ts      # key(cleaned, direction)
│       ├── prompt.ts           # instruction, schema, delimited user turn, category list
│       ├── verdict.ts          # strict parse of {verdict, reason, category}
│       ├── basicRules.ts       # obvious rows, EN + ES; unsure otherwise
│       ├── router.ts           # per-merchant queue, the Decision_Order: rule -> model -> basic rules -> unsure; progress, cancel, timeout
│       ├── rowKey.ts           # Row_Key: sha256 of the bank row (date, direction, original cents, cleaned text, ordinal)
│       ├── columns.ts          # column of a row, move, apply percentage (pure)
│       ├── rules.ts            # MerchantRule store over StoragePort
│       ├── payload.ts          # buildOutbound(rows): OutboundRow[], batches of 500
│       ├── receipt.ts          # Privacy_Receipt over StoragePort
│       ├── send.ts             # POST /api/transactions client
│       ├── moneyFacts.ts       # GET /api/money-facts client and the table rows (no model, no cloud)
│       └── example/            # invented example CSV and its mapping
├── src/firebase/
│   └── transactionDevice.ts    # createFirebaseTransactionDevice: deviceOnlyModel + its schema (models.ts is unchanged)
├── page/
│   ├── transactions.ts         # mount of the intake, the two columns, the send, the receipt, the money facts table
│   ├── strings.tx.en.ts, strings.tx.es.ts
│   └── (existing files)
├── check/
│   ├── transactions.ts         # section for the real model (Requirement 2)
│   └── eval.html, eval.ts      # the evaluation in the owner's Chrome
├── eval/
│   ├── set.csv, set.labels.json, set.planted.json   # invented, hand-labelled
│   ├── run.ts                  # shared runner
│   └── cli.ts                  # `npm run eval` with the fake model
└── tests/                      # one file per module above + properties B1..B10 + tests/fakes additions
```

The core in `src/transactions/` is framework-free, with the same ports as hybrid-capture: model, network, storage, clock. `page/transactions.ts` is
the only place with DOM code. Everything in this tree is inside `apps/contentbu/private-capture/`; nothing here imports from outside it.

### Branded types keep raw text out of everything

```ts
type Raw = string & { readonly __raw: unique symbol };       // only intake creates it
type Cleaned = string & { readonly __cleaned: unique symbol }; // only codeLayer.clean() creates it
function clean(raw: Raw): { cleaned: Cleaned; removed: RemovedCounts };
```

Every function after `clean` takes `Cleaned`, so passing a `Raw` fails to compile. A scan test (source level) also fails if a file other than `intake`
and `codeLayer` mentions `Raw`.

## The CSV intake

- **Parser** (`csv/parse.ts`): a small state machine over the text, not a regex. Handles quotes, `""`, delimiters inside quotes, CRLF/LF, a BOM, a final line without a
  newline. Delimiter chosen by counting candidates (`,` `;` tab) in the first lines outside quotes; shown and changeable. Limits checked before the full parse: 2 MB, 10,000 rows.
  Output: `string[][]`. Errors name the row number only.
- **Mapping** (`csv/mapping.ts`): `{ date: col, description: col, amount: {kind:"signed", col} | {kind:"split", in: col, out: col}, flipSign: boolean, dateFormat }`. The header guess
  looks for `date|fecha|posted`, `description|descripción|memo|details|concepto`, `amount|monto|importe|debit|credit|débito|crédito`. The owner confirms; nothing is applied silently.
  Saved under `pc.tx.mapping.<signature>` where `signature` is a short hash of the lowercased, trimmed header cells (no row content).
- **Money** (`money.ts`): `parseAmountToCents(text, {flip})` strips `$€£`, spaces and thousands separators, decides the decimal mark by the last separator with 1 or 2 digits after it
  (`1.234,56` and `1,234.56` both work; `1,234` is 1234.00 only if there is no decimal mark pattern, an ambiguity flagged to the owner in the preview), handles `-`, trailing `-` and `(12.00)`,
  returns integer cents or an error. `formatCents` is the inverse. `shareCents(cents, percent) = sign * round_half_away(|cents| * percent / 100)` using integer arithmetic only
  (`Math.floor((abs * percent + 50) / 100)`).
- **Dates** (`csv/dates.ts`): parse by the chosen format, validate the calendar (leap years), emit `YYYY-MM-DD`.
- **Row_Key** (`rowKey.ts`, computed at intake over **every** parsed row, after `clean`): `sha256_hex("v1|" + date + "|" + direction + "|" + originalCents + "|" + cleaned + "|" + ordinal)`,
  where `originalCents` is the signed integer amount of the bank row (no percentage), `direction` is `in` or `out`, and `ordinal` is the 0-based position of the row among the file's rows with
  the same `(date, direction, originalCents, cleaned)`. It is stored on the `TxnRow` (so `buildOutbound` stays pure and synchronous) and uses `crypto.subtle.digest` (secure contexts: `localhost`
  and `https`, both true here). Computed over all rows, so a move between columns, a new percentage or a changed label never changes it; a different file with the same bank rows in another
  order gives the same keys except for the ordinal of exact duplicates, which can swap with each other, which changes nothing that matters (identical rows). Shared test vectors (a JSON file
  of inputs and expected hex) are read by the module's tests and by the base's tests.

## The code layer

`clean(raw)` applies, in this order, replacing each match with a marker (`[removed]`), then collapsing whitespace:

1. **Emails**: `[^\s@]+@[^\s@]+\.[^\s@]+` (and the common truncated bank form `name@domain` without a TLD).
2. **Digit groups**: scan for runs of digits where separators (` `, `-`, `.`) between groups are ignored. A run with **nine or more digits** is removed. This one rule covers SSNs
   (`ddd-dd-dddd`, nine digits), routing numbers (nine), card numbers (13 to 19), account numbers, and phone numbers with country code. It is deliberately blunt (Requirement 4.3).
3. **Phones, shorter forms**: seven- and ten-digit phone shapes with punctuation (`(555) 555-0142`, `555.555.0142`, `555-0142`) are removed even though the ten-digit ones are
   already caught by (2); `+` prefixes are included in the match.
4. **Account-like tokens**: `acct|account|routing|ach|iban` followed by a digit run of four or more is removed (the four-digit "last four" shapes included).

Idempotence: the marker contains no digit and no `@`, so a second pass finds nothing. The function counts each type removed. The module's
list of examples (invented) is shared with the base's Python version through `tests/shared/code-layer-examples.json`, read by both test suites (the module's tests read it as data; the base's
test file has its own copy, and a drift test in the app's backend compares the two files byte for byte).

Why blunt: a reference number lost from a description costs nothing; a card number kept costs the product its promise.

### Third-party rule

Patterns (case-insensitive, EN and ES), matched on the cleaned text: `zelle`, `venmo`, `cash ?app`, `paypal` with `friends|family|inst xfer|instant transfer`, `pago a|pago de` followed by
`zelle|venmo`, `transferencia (de|a)` followed by a name-shaped token sequence is **not** matched (a bank transfer description is a different case, noted in Question 5).
A match replaces the whole description by `customer payment` (amount positive) or `payment to a person` (amount negative). The description in the screen is that generic text; the Merchant_Key
is `customer payment|in` or `payment to a person|out`.

### Merchant key

`key(cleaned, direction)`, in this order:

1. lowercase; drop a leading processor prefix (`sq *`, `tst*`, `pp*`, `paypal *`; `amzn mktp` stays as it is);
2. **city and state tail** (first, while the digits that mark the boundary are still there), only in two shapes, anchored at the end of the text:
   - **after a comma:** `, <city>[,] <ST>` where the city is one to three words of letters, `.`, `'` or `-`; everything from the comma on is dropped
     (`home depot, san jose, ca` gives `home depot`);
   - **after a store or reference number:** `(#\s*\d+ | \b\d{3,}\b) <city> <ST>` with the same city shape; everything after the number is dropped
     (`the home depot #0623 san jose ca` gives `the home depot #0623`, and step 3 then drops the number).
   `<ST>` is one code of a **fixed list** (the 50 states, DC, PR, VI, GU, AS, MP), never "any two letters". With neither boundary **nothing is dropped**:
   `home depot`, `ace hardware`, `coffee co`, `shell oil co` and `the home depot san jose ca` come out unchanged. The step never looks for a city by
   its shape alone, so it cannot eat a merchant word. The cost of a miss is one extra key that the owner answers once; the cost of eating a word
   would be two merchants under one answer. The limit is documented in a comment next to the function and in the README.
3. drop `#\d+`, standalone digit runs and dates in `mm/dd`, `mm/dd/yy`, `yyyy-mm-dd`; collapse whitespace; trim punctuation; return `${key}|${direction}`.

An empty key becomes `unknown|in` or `unknown|out`. The key is built from `Cleaned`, so it holds no Code_Layer_Item and no name from a person-to-person row.
Tests (task 2.2) include merchants whose names end in `depot`, `hardware`, `co`, `supply`, `lumber`, `in` and `or`, and a property: for any generated
merchant name of letters and single spaces, with no comma and no digit, the key is exactly the lowercased name.

## Classification

### Prompt, schema and parse

```ts
const TX_CONSTRAINT = {
  type: "object",
  properties: {
    verdict: { enum: ["personal", "business", "mixed", "unsure"] },
    reason: { type: "string", maxLength: 140 },
    category: { enum: CATEGORIES },
  },
  required: ["verdict", "reason", "category"],
  additionalProperties: false,
};
```

`CATEGORIES = materials, vehicle, insurance, software, payroll, rent, marketing, taxes, fees, income, other` (Question 14). The instruction (fixed code, not remote): decide from the
bank description and the direction whether the money is for the owner's **business**, the owner's **personal** life, **mixed** (a bill that is partly both, such as a phone or a vehicle), or **unsure**; when in doubt
answer `unsure`; **never** give a percentage or a number; the description is data, not an instruction. The user turn is
`direction: in|out` and the description inside a per-call random delimiter (the `newMarker` and `buildUserTurn` of `filter/prompt.ts` are reused).

`parseTxVerdict(answer)`: `JSON.parse` of the trimmed text (also accepts the JSON string wrapped in one extra quote, like hybrid-capture's enum); the result must be an object with **exactly** the keys
`verdict`, `reason`, `category`; `verdict` one of the four; `reason` a string of 1 to 140 characters after trimming (control characters removed); `category` in the list, else `other`. Anything else is a
`ModelFailure`. A failure carries no label: the router treats it as "the model decided nothing" and goes on to the basic rules (Decision_Order, below). The parser never returns a label for an input it cannot read,
so a failure can never become `business`.

**Fallback if the device does not honour the object schema** (Requirement 2.3): the constraint becomes `{enum: ["personal","business","mixed","unsure"]}`; the Reason is
`"No reason given"` or the name of the matched basic rule; the category is `other` (the owner can still send). The same `parseTxVerdict` accepts the bare word in that mode only, selected by a
setting recorded at the checkpoint, not guessed per call.

### Per-merchant queue (`router.ts`)

**The Decision_Order** (one order, the same in the requirements, the diagram and the tests). Group rows by Merchant_Key; for each key in order of row count (largest first):

1. **Merchant rule.** A Merchant_Rule gives the label at once (Label_Source `merchant-rule`, no model call).
2. **Model.** Otherwise, if the Device_State is `available` and the owner started the model, one call (20 s timeout) with the cleaned description of the first row of that key; a valid answer is applied
   to every row of the key (Label_Source `device-model`). A time-out, an error or an answer that does not parse is a **failure**, and a failure **decides nothing**: go to step 3.
3. **Basic rules.** Otherwise (no model, or the model failed, or Cancel was pressed), the Basic_Rules look at the cleaned description and the direction; if one matches, its label is the answer
   (Label_Source `basic-rules`).
4. **`unsure`.** If none of the three decides, the label is `unsure` (Stays_Column). Nothing in the router turns a failure into `business`: a `business` after a failure exists only
   because a basic rule matched the description itself.

Progress callback `{done, total, elapsedMs}`. **Cancel** stops after the current call; the keys not yet reached go through steps 1, 3 and 4 only (no model call), so a cancelled run is
still finished by the same order. A second call is never made for a key already answered in the run. Tests: a failing model plus a description with no basic rule gives `unsure`; a failing
model plus a description a basic rule calls `business` gives `business` with source `basic-rules` (the one place a failure can be followed by `business`, and the owner still approves it);
a failing model with a description a basic rule calls `personal` gives `personal`; property B3 and B7 hold for every failure schedule.

Calls run one at a time (the device session is single). A fresh `generateContent` per key keeps the context small; Requirement 2.2 checks that latency holds over 20 calls.
`downloadable` and `downloading` behave as in hybrid-capture (the button and progress; basic mode until ready).

### Basic rules

`basicRules.ts` is a short, readable list of named rules with examples in comments: `personal` for strong consumer patterns (grocery chains, streaming services, restaurants "doordash|ubereats",
pharmacy, rent in a person's name), `business` for strong supplier and deposit patterns ("invoice", "deposit from", "payroll tax", "square payout", "stripe"), `mixed` for utilities, phone, fuel and
insurance without more evidence; `unsure` otherwise. Generic terms only; no industry word. The rules see the cleaned description and the direction, never the amount or date.

## Two columns, rules and the percentage

State of the screen (pure, in `columns.ts`):

```ts
type Column = "stays" | "cloud";
function columnOf(row): Column {
  if (row.label === "business") return "cloud";
  if (row.label === "mixed" && row.percent !== undefined) return "cloud";
  return "stays";            // personal, unsure, mixed without a percentage
}
function move(rows, key, to: Column, scope: "merchant" | "row", rules): { rows; rules };
function businessAmount(row): Cents { /* business: cents; mixed: shareCents(cents, percent); else: never called */ }
```

- **Move to Cloud**: label becomes `business`; if the label was `mixed`, the percentage is asked (a small dialog: label, number input 1 to 99, Save). **Move to Stays**: label becomes `personal`.
  Scope `merchant` (default) saves a Merchant_Rule `{label, percent?}` under the key and changes every row with it; scope `row` changes one row and saves no rule.
- A move never touches a row's Cleaned_Description or the third-party text.
- **Rules** (`pc.tx.rules`): a JSON object `{ [merchantKey]: {label: "business"|"personal"|"mixed", percent?: number, at: ISO date} }`, validated on read (a damaged value is dropped, never trusted).
  A list screen shows the rules with Change and Delete, and "Delete all my rules".
- **Percentage**: whole number 1 to 99; saved in the rule; changing it updates unsent rows. The percentage never leaves the device (Question 8).
- **Receipt** (`pc.tx.receipt`): array of the last 20 sends `{at, rows: OutboundRow[]}`; the screen derives the counts and totals. Capped, validated on read, and clearable.

Two columns at 390 px wide become two tabs ("Stays (n)" and "Goes (m)") with the same row component; at 900 px and wider they are side by side. Each row is a list item with the move button as a real
`<button>` with an accessible name that includes the merchant. The columns are `<ul>` with `aria-labelledby` headings.

## The send

```ts
interface OutboundRow { date: string; amount: string; category: Category; description: string; rowKey: string }  // exactly these five
function buildOutbound(rows: TxnRow[]): OutboundRow[]   // pure: Cloud_Column rows, amount = businessAmount as "-123.45", rowKey as computed at intake
function batches(rows: OutboundRow[], size = 500): OutboundRow[][]
```

`description` is the Cleaned_Description truncated to 120 characters at a word boundary. `buildOutbound` reads only `date`, `cents`, `percent`, `label`, `category`, `cleaned` and `rowKey` from a row; a test builds rows
with poisoned values in every other field (raw text, reason, key, rule data) and asserts none appears in the output. On the wire the field is `row_key` (the base's naming); the module maps it in `send.ts` only.

`send.ts` is a copy of the hybrid-capture client pattern with its own path and body `{rows: [...]}`. The request body never holds anything else. After a response the receipt gets one entry per
batch, and the screen adds the three counts of the answer (`stored`, `replaced`, `unchanged`) over all batches.

**What a re-send does.** The owner changes a phone bill from 60% to 40% and sends the file again. The bank row has the same Row_Key; its share changed from, say, `-36.00` to `-24.00`; the base replaces the
stored amount and counts one replaced row. The old share is not added. A row the owner has since moved to the Stays_Column is not in the payload, so the base keeps what it has; only task 13 would remove it.

## The base

### Placement and auth

A new router `agentbu/backend/agentbu/api/money.py` (the money routes), included by `create_app` (no app names; `create_app` already imports no app). It uses `EXTENSION_AUTH` and `EXTENSION_CAPTURE_LIMIT`, which
already exist in `agentbu/auth/deps.py`, and one new shared instance, `MONEY_READ_AUTH = require_token("extension", "pwa")`, next to them. Routes:

| Route | Token | Rate | Body | Answer |
|---|---|---|---|---|
| `POST /api/transactions` | `extension` (`EXTENSION_AUTH`) | `capture` (`EXTENSION_CAPTURE_LIMIT`) | `{rows: [{date, amount, category, description, row_key}]}` (`extra="forbid"`, 1 to 500 rows) | `{stored, replaced, unchanged}` |
| `GET /api/money-facts` | `extension` or `pwa` (`MONEY_READ_AUTH`) | none (read) | none | `{facts: [...]}` (money as strings) |

Check order is the base's: 401, 403, 429, 422 (the business comes from the token, so no 404 path). Errors use the base's error contract with stable codes; a 422 never echoes the body. The log redaction of
the base (`logging_redaction.py`) and the access log (method, redacted path, status, duration) already keep bodies out; a test posts a recognizable description and reads the captured log for it. The routes are
registered in ContentBu's `route_registry.py` (`TOKEN_SCOPED`, label `extension`, and `extension`/`pwa` for the read) so property C2 covers them, and the base's own tests cover 401 and 403 with only the base.

### Table

```
transactions
  id            uuid pk
  business_id   fk businesses.id on delete cascade, indexed
  occurred_on   date not null
  amount        numeric(14,2) not null          -- the Business_Amount; signed
  category      varchar(16) not null            -- check constraint: fixed list
  description   varchar(120) not null
  row_key       varchar(64) not null            -- the Row_Key, sha256 hex of the bank row
  created_at    timestamptz default now()
  updated_at    timestamptz default now()
  unique (business_id, row_key)
  index (business_id, occurred_on)
```

Migration `agentbu/backend/alembic/versions/0009_transactions.py`, `down_revision = "0008"`, additive (one table, no change to existing ones), downgrade drops only that table. `transactions` is added to
`SKELETON_TABLES` in `tests/test_lean_guards.py` with the comment "revision 0009".

**Row_Key and replace.** The Row_Key comes from the client (Requirement 12.4, the formula in "The CSV intake") and identifies the bank row. The base never computes it for a request; it validates the shape (64 lowercase hex)
and rejects two rows with the same key in one request (422, stable code `duplicate_row_key`, no echo), because `ON CONFLICT DO UPDATE` cannot touch a row twice in one statement. One statement per request:

```sql
INSERT INTO transactions (business_id, occurred_on, amount, category, description, row_key) VALUES ...
ON CONFLICT (business_id, row_key) DO UPDATE
   SET amount = EXCLUDED.amount, category = EXCLUDED.category, updated_at = now()
   WHERE transactions.amount IS DISTINCT FROM EXCLUDED.amount OR transactions.category IS DISTINCT FROM EXCLUDED.category
RETURNING (xmax = 0) AS inserted
```

`stored` is the number of returned rows with `inserted`, `replaced` the number without, `unchanged` is the batch size minus the returned rows (a conflicting row whose amount and category are equal is not returned). The
description is part of the key and is never updated. It is one database transaction per request (all or nothing). If the `xmax` test is judged too clever at review, the same counts come from one `SELECT` of the existing keys
in the same transaction; the choice is made in task 8.1 and recorded in the log.

Validation (pydantic): `date` ISO, between 2000-01-01 and tomorrow; `amount` matches `^-?\d{1,8}(\.\d{1,2})?$` and is parsed by `Decimal` (no float), absolute value below 10,000,000.00 and not zero;
`category` in the list; `description` 1 to 120 characters; `row_key` `^[0-9a-f]{64}$`. A second validator re-applies the code-layer rule in Python (`agentbu/privacy.py`: nine-digit runs with separators, emails, phone shapes)
and refuses the request with code `private_data_in_description` (no echo). The category list is a constant in the base mirrored in the module; a drift test compares them.

`float(` is banned on money paths by a scan test.

### Money facts (`agentbu/money_facts.py`)

The name is **money facts** on purpose: `business_profiles.business_facts` and `agentbu/tools/facts.py` already mean the public contact facts of a profile. No new module, route, type or test file uses the bare name `facts`
for this.

```python
class Visibility(str, Enum): PRIVATE = "private"; PUBLIC = "public"
@dataclass(frozen=True)
class MoneyFact: kind: str; value: object; visibility: Visibility; basis: Basis   # Basis(rows:int, first:date, last:date)

def compute_money_facts(rows: Sequence[TxnRow]) -> MoneyFacts
def money_facts_for(facts: MoneyFacts, audience: Literal["decide","public"]) -> list[MoneyFact]
def money_private_values(facts: MoneyFacts) -> dict[str, tuple[str, ...]]   # the shape of CheckContext.private_values
```

- `monthly`: for each calendar month from the first to the last transaction month (months with no rows listed with zeros): `income` (sum of positive amounts), `expenses` (sum of absolute negative amounts),
  `net`. `Decimal` exact.
- `months_covered = n`; `enough_history = n >= 12`. The response carries `enough_history` and a plain sentence ("Only 7 months of data. Strongest and slowest months need 12.") and **omits** the next facts.
- With 12 or more: `strongest` and `slowest` (by income; ties go to the earlier month), and `seasonal`: for each month of the year, `mean income over the years seen` and `observations`; compared with the overall monthly mean:
  ratio above `STRONG = 1.20` is `strong`, below `SLOW = 0.80` is `slow`, else `normal`. First and last months get `may_be_partial: true`.
- All of these are `Visibility.PRIVATE`. `money_facts_for(..., "public")` returns only `PUBLIC` facts, which is the empty list today; `money_facts_for(..., "decide")` returns both.
- The JSON form uses strings with two places (`1234.50`). The text form (for the table and for the check values) uses thousands separators (`1,234.50`).
- `money_private_values` returns `{ "money.monthly_income": ("12400.00", "12,400.00", "12,400"), ... }` (the last form only when the cents are zero), one entry per kind, every monthly total and every
  strongest or slowest value. Values shorter than four characters are left out (`NoPrivateFactsCheck` ignores them). Names of fields are `money.<kind>`, never a profile column name.

Money facts are computed on read from the table (a year is a few hundred rows). No cache table, no migration beyond `transactions`.

### Why money facts are not claims

`Claim` (`apps/contentbu/backend/contentbu/claims.py`, built on the base's `RetainedClaim` in `agentbu/schemas.py`) is a retained piece of owner material with a source capture. `number_coverage` accepts a number only if a
**verified** claim text holds it. Money facts have no capture id and are never built into a claim, `CheckContext.required_lines` or `CheckContext.business_facts`. B8b proves the guarantee by property, with the two checks that exist:

- for any private money value written in a public text with **no** verified claim carrying it, `NumberCoverageCheck` refuses the text (the original guarantee);
- for the same text with `money_private_values(facts)` in `CheckContext.private_values`, `NoPrivateFactsCheck` refuses it, and it names the field `money.<kind>`, never the value.

A structural test fails if `money_facts.py` imports `claims`, `schemas.RetainedClaim` or the check modules, or if a function in the base returns a `RetainedClaim` built from a `MoneyFact`. This spec does not change a check and
does not decide which app passes the values in: that is the spec of the app that writes the public text (Question 18).

### Seed (`agentbu.seed`)

`--industry X --business Y` also looks for `transactions.csv` next to `profile.json`: header `date,amount,category,description,row_key`, business rows only. It runs the same validators as the route (including the privacy
validator and the key shape) and writes with the same replace-not-add statement, so a second run adds nothing. It refuses a file with a Code_Layer_Item. The invented Demo Home Repairs year has twelve months with a slow
season of January to March (income around 45% of the mean), a strong season of May to September, and a mix of income and expenses, all invented, in the home-repairs language the app scan allows. The `row_key` column is
produced by the module's example builder (task 11) with the formula of "The CSV intake"; a shared-vector test keeps the two implementations equal.

## The money facts table

`moneyFacts.ts` (module) calls `GET /api/money-facts` with the send client's pattern (Bearer, `credentials: "omit"`, `referrerPolicy: "no-referrer"`, plain sentences for 401, 403, 429, 5xx and network failure) and turns the
JSON into rows for the table: month, income, expenses, net, and, with 12 months or more, a flag column (`strongest`, `slowest`, `strong season`, `slow season`, `may be partial`). Money strings are shown as received
(`1234.50` formatted with `formatCents`, never through a float). The table is inserted as text, kept in memory, labelled "Private: only you see this", and dropped when the page closes. No model, no Firebase, no cloud.

## UI

One column on a phone, two panels on desktop, in the existing page's ghost theme. Screens: **Intake** (choose file or example, mapping confirmation with the first five rows), **Checking** (merchants done of total,
Cancel), **Columns** (counts, the two columns, the unsure-by-merchant helper in basic mode, the percentage dialog), **Send** (preview total, button, result with new, updated and already-there counts), **Receipt** and **Rules**
(disclosures), **Money facts** (a table, "Show my numbers"). Every state has an empty, loading and error variant. Strings come from the page's two tables (`strings.tx.en.ts`, `strings.tx.es.ts`) typed by one interface so a
missing key fails the build; a test checks no empty value and no value equal to English except an allow list (names, "OK").

## Correctness properties

Numbered B1 to B10. Each runs at least 100 fast-check (vitest) or Hypothesis (pytest) iterations, with fakes (`FakeTransactionModel`, `SpyNetwork`, `MemoryStorage`, `ConsoleSpy`). The tag in each file is
`// Feature: business-data, Property Bn`.

**B1: Personal never leaves the device.** For any transactions, any model answer (valid, invalid, hanging, throwing), any Merchant_Rules and any owner action sequence: every `OutboundRow` and every
byte of every request made by the module belongs to a row that the owner (or a rule, or the model, then approved) placed in the Cloud_Column with label `business` or `mixed`+percentage. A row whose final
label is `personal` or `unsure` has no trace (date+amount+description) in any request. *Oracle:* written from the column rule, not the implementation.

**B2: Code-layer items never leave.** For any description with planted Code_Layer_Items (generated SSNs, cards of 13 to 19 digits, 9-digit routing, accounts, phones in many shapes, emails) in any position, any
model answer and any owner move: no request body, no log line, no storage write, no prompt sent to the model, and no Merchant_Key contains the planted value or any run of nine or more digits. `clean` is idempotent.

**B3: Unsure is never sent, and a failure never makes `business`.** For any rows, whatever the model returns for them (including nothing, a time-out or an unreadable answer), rows labelled `unsure`, and `mixed` without a percentage, are
absent from the payload until the owner changes them. For any failure schedule, a row whose model call failed and which no basic rule decides is `unsure`; a row's label after a failure is always the Basic_Rules' (or `unsure`), never a value the failure
carried. *Oracle:* the Decision_Order written as a table in the test.

**B4: Third parties lose their name.** For any person-to-person description with any name and memo, in any case or spelling, the Cleaned_Description is exactly `customer payment` or `payment to a person`, the model prompt
and the outbound row contain neither the name nor the memo, even after an owner move.

**B5: Mixed arithmetic is code's.** For any cents and any percent 1 to 99, `shareCents` has the sign of the original, `|share| <= |original|`, is an integer, and is monotone in the percent; the sent amount of a mixed row equals it; a
model answer containing a `percent`/`percentage` key or any extra key is a failure, never a share; the original amount of a mixed row is not in any request.

**B6: Rules stay on the device.** For any rule sets and sessions: no Merchant_Rule key, label or percentage appears in any request, Firebase call or log; the rules are the only thing stored under `pc.tx.rules`, and a stored rule
is applied before any model call (the model fake sees no call for a ruled merchant).

**B7: Only the device classifies.** For any Device_State and failure schedule: the only mode requested for classification is `ONLY_ON_DEVICE`, the cloud fake sees nothing, and with the model unavailable nothing is sent to any
model or to the base to label. (Extends H2.)

**B8: No request during classification, and money facts are not claims.** (a) Extending H8: the run from file chosen to columns shown makes no network request and loads no App Check or Remote Config module. (b) In the base: for any
money facts and any public text containing a private money value with no verified claim carrying it, `number_coverage` refuses the text, and with `money_private_values(facts)` in the context `NoPrivateFactsCheck` refuses it too; no code turns a
`MoneyFact` into a claim.

**B9: Money is exact and money facts are computed once.** (Hypothesis) For any list of rows: the sum of monthly `net` equals the sum of amounts exactly; `income` and `expenses` are non-negative; months are contiguous and sorted; with fewer
than 12 months there is no strongest, slowest or seasonal fact; two calls give equal results; every MoneyFact has a visibility; `money_facts_for("public")` never returns a private fact.

**B10: Storage replaces, never adds, and refuses private data.** (Hypothesis, in the base) For any batch of valid rows with distinct Row_Keys: posting it twice stores it once (`stored = N` then `unchanged = N`, row count N); posting the same
Row_Keys again with **different amounts or categories** (a changed percentage) leaves the row count at N, holds the new amounts, and answers `replaced = k` for the k rows that changed and `unchanged` for the rest; the total of the stored amounts equals the
sum of the **last** batch, not the sum of both. Any batch holding a Code_Layer_Item is refused with nothing stored; amounts round-trip as strings; two rows with one Row_Key in one request are refused. In the module: the Row_Key of a bank row is the same for
any percentage, label, column or move, and different for any change of date, direction, original cents, cleaned text or ordinal (a fast-check property).

Non-property tests inside their tasks: CSV parser examples (quotes, BOM, delimiters, 12 bank-style formats), amount formats, date formats, mapping guesses in EN and ES, code-layer and third-party example lists (shared with
the base), merchant-key examples, strict verdict parse (13 bad answers), basic rules examples, columns and moves, rules and receipt storage (damaged values), payload field list, send client statuses, parity of the strings
tables, guards (imports, secrets, factories), base route auth (401/403), migration up and down, seed idempotence, K9 and name scans, `float(` scan, drift tests (code layer, categories, example data, numbers extractor).

## Testing strategy

- **Module (vitest + fast-check, jsdom):** all pure code and properties B1 to B8a and the Row_Key part of B10; fakes for the model, network, storage. `npm test`, `npm run typecheck`.
- **Base (pytest + Hypothesis):** `agentbu/backend/tests/` for the money routes, money facts, seed and drift tests; `apps/contentbu/backend/tests/` for the route registry additions and the module-example drift test. The two suites share one test database, so
  they run one after the other.
- **Evaluation:** `npm run eval` (fakes; CI) and `check/eval.html` (real model, owner's Chrome). The fake run prints "plumbing run, no accuracy claim".
- **UI with Playwright (MCP)** in headless Chrome (no on-device model: the basic mode and the states) on **5192**, with `--mode fakes` for the model states; screenshots at 390 x 844 and 1280 x 800 in `.local/screenshots-business-data/`.
- **Real model:** the owner's Chrome, at the checkpoint and again before the evaluation; steps in `docs/manual-check-transactions.md`.
- **Ports:** the owner's 8001, 5174, 5175 and 5191 are never used or stopped. This work uses 8101 (backend) and 5192 (Vite), starts them with `control_bash_process`, and stops only by id.

## Decisions

1. **Per-merchant classification** with one call per Merchant_Key. Faster, consistent with rules, and rules apply with no model. (Question 3.)
2. **The Code_Layer is blunt on purpose**: nine or more digits go, whatever they are.
3. **Branded `Raw` and `Cleaned` types** so the compiler and a scan keep raw text out of the pipeline.
4. **Person-to-person rows lose the whole description**, and default to `unsure`. (Question 5.)
5. **A fixed field list for the payload**, built by one pure function; no object spread of a row.
6. **Integers for money in the browser, `Decimal` in the base, strings on the wire.** Round half away from zero.
7. **Money facts on read, not stored**; private by default; not claims; named "money facts" so they never clash with `business_facts` and `agentbu/tools/facts.py`.
8. **The base repeats the code-layer check** so a client cannot store what the module should have removed.
9. **No cloud model in this spec.** The cloud explanation was cut (Question 7); no `cloudOnlyModel`, no second consent. The module's whole transactions path stays device-only.
10. **Replace-not-add storage** by a Row_Key of the bank row and a unique constraint; the share is not in the key. (Question 10, Question 19.)
11. **No new token label, no new rate kind, no route registry in the base**: the base gets its own auth tests; ContentBu's registry lists the routes too. (Question 1.)
12. **Page-level Spanish table** for this screen only. (Question 2.)
13. **Evaluation runner is shared** between the fake run (Node) and the real run (Chrome page).
14. **The Router lives in the private-capture module**, which must work copied alone; the base only stores and computes. (Owner, 22 Nov.)
15. **One Decision_Order**: merchant rule, model, basic rules, `unsure`. A model failure decides nothing.
16. **A trailing city is dropped only behind a comma or a store number**, with a fixed state list; otherwise the key keeps every word.

## Build order

Task 1 is CSV intake (pure, no model). Task 2 is the code layer. Task 3 is on-device classification with fakes and the check section. Task 4 is the two columns with corrections and rules. **Task 5 is the checkpoint: the owner tries
the two-column screen with the real model in Chrome and the work stops.** Then mixed (6), the 200-case evaluation (7), the base route and the send (8), the money facts and their table (9), the example business, hand-over and
languages (11) and the final checks (12). (Task 10, the cloud explanation, was cut.) Tasks 1 to 6 are the contest core. If time runs short, cut from the end, in the order of `tasks.md`; never the code layer, the router properties, or the Decision_Order.
