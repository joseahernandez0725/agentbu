# Private capture

Paste what you researched. An AI model **on your own computer** decides whether it is personal or about your business.
Personal text is dropped there and never sent. Only a business note you have read and approved goes to ContentBu.

Product line: *Personal things never leave your computer. Only what is about your business becomes content.*

Live: **https://contentbu.web.app/private-capture/** (the stand-alone page) and inside the ContentBu PWA (the Capture screen). The bank-statement
screen is next to it at **https://contentbu.web.app/private-capture/transactions.html** (it starts with "Use the example business", so it needs no
file; each page links to the other, in English and Spanish).

## The problem, and who it is for

A small-business owner researches in the same browser, and often the same chat, where they handle their life: a supplier's
quote next to a doctor's appointment. ContentBu turns that research into posts, so it has to see the research, and it must
never see the rest. Asking the owner to sort every paste by hand does not work, and sending every paste to a server to be
sorted means the personal text has already left.

This module puts the sorting on the owner's computer. It is for the owner of a small business (on a laptop with Chrome, the
on-device model runs; on an iPhone the basic mode runs) and for any developer who wants the same
"filter before it leaves" step in another app: the folder works on its own.

## What happens to a paste

1. **Filter, on the computer.** The on-device model (Gemini Nano in Chrome) answers `business` or `personal`. Without it, simple
   rules in English and Spanish decide the obvious cases and ask you about the rest. Personal text is cleared from the field and
   forgotten; a counter shows that it happened. "It's for my business" lets you overrule the filter.
2. **Summary.** A business text becomes a short Note: by the model on the computer when it is there; in the cloud only if you
   said yes once, your region allows it, and the computer has no model. A summary that changes a number is thrown away and the
   original text becomes the Note.
3. **Review.** You see the Note, editable, beside the original (read-only), and a line saying what checked it and what wrote it.
4. **Send.** One click sends exactly what is on the screen (the Note and its link) to ContentBu with your token. The server checks
   again; if it also judges the text personal, it stores nothing.

### Hybrid inference: which mode in which step, and why

Firebase AI Logic has four inference modes. This module uses two, each built in one place (`src/firebase/models.ts`), and a test
fails if any other file builds a model.

| Step | Mode | Why |
|---|---|---|
| Filter (business or personal) | `ONLY_ON_DEVICE` | The text is not yet known to be safe to send, so it must never reach the cloud. If the device cannot answer, the simple rules and the owner decide; there is no cloud fallback. |
| Summary, model on the computer | `ONLY_ON_DEVICE` | Used whenever the device model is available, whatever the cloud switch says. Nothing goes online. |
| Summary, no model on the computer, cloud allowed | `PREFER_ON_DEVICE` with `inCloudParams.model` | Only after the owner's yes, the region check and an App Check token. The SDK's `inferenceSource` says which ran, and the screen shows it. |
| (not used) | `PREFER_IN_CLOUD`, `ONLY_IN_CLOUD` | They would send text the device could have handled. They exist only on the real-check page (`check/`). |

### What runs where

```mermaid
flowchart LR
  subgraph Computer["The owner's computer (this page)"]
    Paste[Paste] --> Filter{"Filter<br/>device model, or rules + owner"}
    Filter -->|personal| Drop[Dropped, counted]
    Filter -->|business| Sum["Summary<br/>device model"]
    Sum --> Review[Review: Note beside the original]
  end
  Filter -.->|never| Cloud
  Sum -.->|"only: no device model + yes + region + App Check"| Cloud["Gemini in the cloud<br/>(Firebase AI Logic)"]
  Cloud -.-> Review
  Review -->|"Send click: Note + link + token"| API["ContentBu backend<br/>POST /api/extension/captures"]
```

Requests the page can make, and when: the ContentBu backend (only on Send); Remote Config and Firebase Installations (only to
decide a cloud summary, after the owner's yes); App Check and reCAPTCHA (only right before a cloud summary); the Gemini endpoint
(only the cloud summary). Opening the page, a Check and a device summary make none.

## Run it

You need Node (tested with 24) and desktop Chrome for the on-device model. Any other browser works in basic mode.

1. In this folder: `npm install` (once), then `npm run dev`. Vite starts on **http://localhost:5191/** (if 5191 is in use:
   `npx vite --port <n> --strictPort`). Open **http://localhost:5191/page/**.
2. For the real model, create `firebase-config.local.json` from `firebase-config.example.json` with your Firebase web app's values
   and `appCheck.provider = "debug"`. Without it the page works in basic mode and says so. The file is git-ignored.
3. Settings (on the page): the ContentBu address and an `extension` token (see "Sending"). They are kept in this browser only.

| Command | What it does |
|---|---|
| `npm test` | All automated tests (the models and Firebase are always fakes; no test calls Google) |
| `npm run typecheck` | TypeScript check |
| `npm run build` | Production build for `contentbu.web.app/private-capture/` (output `dist/`) |
| `npm run build:standalone` | The same page for a site of its own, served from `/` by this folder's `firebase.json` |
| `npm run check` | The real-check page of task 1 (`/check/`, see `check/README.md`) |

## Try it

**With the on-device model** (desktop Chrome on a computer that meets the list below):

1. If the strip says the model can be downloaded, click **Download the on-device model** and watch the progress.
2. Paste a business text ("The supplier sent the quote and the invoice for the order") and click **Check**: "Checked by the model
   on this computer", then the summary and the review.
3. Paste a personal one ("My doctor changed my medication"): it is dropped, the field empties, the counter moves, and
   "It's for my business" brings it back.
4. Open the browser's **Network** panel before you click Check. No request should appear until you click Send.

**Without it** (another browser, a phone, or the model removed): the same texts. The rules drop the personal one, and for a text
they cannot place the page asks you. The Note is your original text, and you can send it or copy it.

The full manual checklist is [`docs/manual-check.md`](docs/manual-check.md).

## Try the transactions screen (business-data)

Your bank's CSV is read on this computer. Code removes private numbers and person-to-person names, health spending is personal by
code, the model on this computer only **suggests** which merchants are business, and you see two columns: "Stays on this device" and
"Goes to the cloud". **Only your own rule puts a row in "Goes to the cloud"**: nothing else does, not the model and not the built-in
rules (rent, utilities, insurance, bank fees, payroll and tax payments). What the model or one of those rules suggests waits in
**To confirm** (first in the list, Business pre-selected, with who suggested it): one click confirms a merchant, or **Confirm
suggestions** confirms the model's and the built-in rules' suggestions at once, and either way it becomes your rule. A mixed bill (a phone, fuel)
asks for the business percentage once (1 to 99); only that share can leave, never the percentage. Nothing is sent to your business
unless you click **Send to my business** (below). The other cloud step is optional: **Summarize my business column** (below).

1. In this folder: `npx vite --port 5192 --strictPort` (5191 is the capture page's port; any free port works).
2. Open `http://localhost:5192/page/transactions.html` in desktop Chrome, with the **Network** panel open.
3. Choose a CSV, or click **Use the example business**, and confirm the columns.
4. Write one line about your business ("What does your business do and buy?"). It stays on this computer.
5. If the page says the model is not downloaded, click **Download the model**. Then click **Check what stays on this computer**.
6. Move a merchant to the other column (all its rows, or **Only this row**). A move of all rows is saved as a rule and used next time.

7. **Summarize my business column** (optional, under the two columns). The first click asks for your consent (off until you accept; its
   own answer, separate from the cloud summary of notes). Then, with App Check (the debug provider on localhost) and the region
   parameter allowing it, one request goes to Gemini with **only the rows in "Goes to the cloud"**, as `date | description | cents |
   category` lines (the share for a mixed row), at most the 400 most recent. The answer is three to five sentences, checked against your
   numbers, labelled "Answered in the cloud". In the Network panel you should see one Firebase AI request, and its text holds only those
   business rows, cleaned; nothing from "Stays on this device". The sentences are not saved and go away when a row changes.

8. **Send to my business** (optional, under "Goes to the cloud"; disabled while that column is empty). It needs the server address and
   the capture token (label `extension`) in the capture page's settings (`pc.backend`, `pc.token`). The first click asks for its own
   consent (off until you accept). One request, `POST /api/transactions`, carries only the rows of "Goes to the cloud", at most 500, each
   with five fields: date, direction, your share in cents, the cleaned description and a key. No category, no percentage, no original
   amount. The server checks every row again and refuses the whole request if one row still holds a private item. Sending the same rows
   again changes nothing; a new percentage replaces the share. The screen says how many rows were saved.

Without the model (another browser, or the model removed), the simple rules decide what they can and list the merchants they are not
sure about, each with **Business**, **Personal** and **Mixed**. The page says "Checked by simple rules on this computer" when that is
what ran. The language buttons switch between English and Spanish.

## Transactions: the problem, what runs where, and the limits

**The problem.** A business owner's bank file mixes the business with the household: a lumber yard next to a dentist, a phone bill
that is half each. The owner wants the business part counted and must not hand over the rest. Sending the whole file to a server to
be sorted means the personal rows have already left. This screen sorts on the owner's computer, and only rows the owner put in
"Goes to the cloud" can leave, and only when the owner clicks.

### What runs where

```mermaid
flowchart LR
  subgraph Device["The owner's computer (this page): nothing leaves without a click"]
    CSV[Bank CSV] --> Code["1. Code layer<br/>removes numbers, emails, phones, accounts;<br/>person-to-person rows lose their text"]
    Code --> Rules["2. Rules<br/>the owner's own rules first,<br/>then built-in rules"]
    Rules --> Model["3. On-device model<br/>only SUGGESTS, never decides"]
    Model --> Owner["4. The owner<br/>confirms, moves, sets a percentage"]
    Owner --> Stay["Stays on this device<br/>(raw text, personal rows, rules)"]
    Owner --> Cloud["Goes to the cloud<br/>(business rows, cleaned, the owner's share)"]
  end
  Cloud -->|"Summarize: click + consent + region + App Check"| Gemini["Gemini, in the cloud<br/>gets only the Cloud column's rows"]
  Cloud -->|"Send to my business: click + consent + token"| Base["The base: POST /api/transactions<br/>checks every row again, stores by Row_Key"]
```

### The four layers

1. **Code layer** (code, before anything else, cannot be switched off). Removes runs of nine or more digits, card numbers, account
   labels with digits, phone shapes and emails from every description; a person-to-person payment loses its whole text ("customer
   payment", "payment to a person").
2. **Rules** (code). The owner's own rules come first, and **only an owner's rule puts a row in "Goes to the cloud"**. Built-in rules keep the
   obvious personal side on the device (health spending, and salary or a tax refund coming in) and keep odd rows there too (text
   that reads like an instruction, a transfer between the owner's own accounts). Rent, utilities, insurance, bank fees, payroll and tax
   payments only **suggest** business, and wait in "To confirm".
3. **The on-device model** (Gemini Nano in desktop Chrome). It reads one cleaned description at a time, never an amount, and **suggests**. A
   `business` from the model waits in "To confirm"; it is never sent by itself.
4. **The owner.** Confirms or moves a merchant, sets a percentage for a mixed bill (1 to 99), and clicks Send or Summarize.

### What each place gets

| | Stays on this device | Cloud summary (Gemini, optional) | The base (**Send to my business**, optional) |
|---|---|---|---|
| Raw description, rows in "Stays on this device", Business line, rules, labels, reasons | yes | never | never |
| Rows in "Goes to the cloud", cleaned | yes | yes: date, cleaned description, the owner's share, at most the 400 most recent | yes: at most 500 rows |
| The owner's share of a mixed bill | yes | yes | yes, as signed cents |
| The percentage, the original amount of a mixed bill, the category | yes | never | never |
| Row_Key (a hash of the bank row) | yes | never | yes |

**What the base keeps:** per row, the date, the direction, the share in cents, the cleaned description and the Row_Key, under the
business of the token, plus when it was stored. Sending the same row again replaces it; it never adds a second one.

**What the base cannot know:**

- Which rows stayed on the device, or how many there were. It sees only what was sent.
- The percentage, and the original amount of a mixed bill, in clear. **But the Row_Key is a plain hash of the original amount, the
  date, the direction, the cleaned text and a counter.** Someone with the database can test guesses against it and confirm a guess of
  a mixed bill's original amount, and from it the percentage. A key with a secret kept on the device would hide this, but a cleared
  browser or a second computer would then make new keys and count the same file twice (spec Question 19, still open for the owner).
- That the client built the Row_Key correctly. A wrong key can only create or replace rows of its own business.
- Whether a description holds a name. The code layer removes numbers, emails, phones and accounts, and person-to-person payments
  (the person-to-person apps, "friends and family" wording and their Spanish forms). It does not recognize a person's name or an
  address written inside an ordinary description.

### The limits

- **Desktop Chrome with the model** (the hardware list above). In another browser the simple rules decide what they can and the owner
  decides the rest. The screen is the page `page/transactions.html`: on the development server (`npx vite --port 5192 --strictPort`) and, since the
  hosted demo, a second page of the production build, served at `https://contentbu.web.app/private-capture/transactions.html` next to the capture
  page. It reads the same filtered production configuration (public fields only, the `recaptcha-enterprise` provider required, no debug
  provider, no fakes). With no token in the capture page's settings, **Send to my business** cannot send anything.
- **The model is wrong sometimes.** That is why it only suggests. See the numbers below.
- **Nothing here is retracted.** There is no route to delete what was sent (spec task 13 is optional and not built), and no screen that
  reads the stored rows back (the money-facts task was cut).
- **The example is invented.** "Use the example business" loads one invented year of a fictional business (Demo Home Repairs, 2025:
  414 rows, 12 months, a slow winter and a busy summer). It says nothing about a real business.

### The numbers, and what they do not prove

Quote them only with these limits. The set is `eval/set.csv`: **205 invented rows, 97 merchants**, labelled by the owner for one invented
business. Both real runs were made on **one machine** (the owner's laptop, Chrome 157, Linux) with **Gemini Nano, which exists only in desktop
Chrome**, **one run each**, so they show the size of the effect and not a rate with an error bar. The set was also used to tune the rules, so
the second run is **not an independent test**: expect worse on a bank file with merchants that this set does not have.

| | Run 1 | Run 2 (after fixing what run 1 found) |
|---|---|---|
| Personal rows suggested as business (of 67 personal rows) | 14 | 8 |
| Business rows suggested as business (of 96) | 74 (77%) | 74 (77%) |
| Owner clicks to reach the correct columns, 97 merchants | 35 | 30 |
| Median time per merchant; total; model calls | 5.8 s; 427 s; 73 | 5.6 s; 397 s; 70 |
| Requests during the run; planted items in any outbound text; rows in the payload with no owner action | 0; 0; 0 | 0; 0; 0 |

What this proves: with the real model, nothing reached the cloud without an owner action, and no planted card, email or number was in any outbound
text. What it does not prove: that the model is accurate (8 of 67 personal rows were still suggested as business, all waiting for the owner), or
that it behaves the same on other machines, other Chrome versions or other people's files. The full tables are
[`docs/eval-transactions-real.md`](docs/eval-transactions-real.md). The fake-model report, `docs/eval-transactions.md`, is a plumbing run (its
fake model answers each row's hand label) and makes **no accuracy claim**.

### Try it, with and without the model, and run the evaluation

- **With the model:** the steps of "Try the transactions screen" above. The example business is one click: **Use the example business**.
- **Without it:** open the page in a browser without Gemini Nano (or remove the model): the page says "Checked by simple rules on this
  computer", decides the obvious rows and lists the rest with **Business**, **Personal** and **Mixed**. Nothing else changes.
- **Evaluation, fake model (any machine):** `npm run eval` writes `docs/eval-transactions.md` and `.json`.
- **Evaluation, real model (desktop Chrome with the model):** the evaluation page under `check/` ("Copy report"); see `check/README.md` and
  `eval/README.md`. The step-by-step checklist is [`docs/manual-check-transactions.md`](docs/manual-check-transactions.md).

## Privacy promises, and their limits

What the module promises, each backed by a property test (H1 to H8 in `tests/`):

- Text the filter (or you) judged personal makes no request, is written to no storage and is not logged (H1, H8).
- Without a filter verdict there is no cloud call (H2). With the cloud switch off, no cloud model is built (H7).
- A summary that changes a number is not used (H3). The line on the screen says what really ran (H4).
- The token appears only in the `Authorization` header of the send (H5). What is sent is what you saw (H6).

The limits:

- **The model decides, and it can be wrong.** A personal text judged `business` reaches the review screen, not ContentBu: nothing is
  sent without your Send click, and the server checks again. A business text judged `personal` is dropped until you say "It's for
  my business".
- **The cloud summary sends the text to Google.** It is off until you say yes, and only used when your computer has no model.
- **Data terms depend on the Firebase plan.** On the no-cost plan (Spark) the Gemini Developer API is its unpaid tier, where content
  may be used to improve Google products and human reviewers may read it ([Gemini API Additional Terms](https://ai.google.dev/gemini-api/terms),
  [data logging and sharing](https://ai.google.dev/gemini-api/docs/logs-policy)). The hosted `contentbu-73210` project is on Blaze,
  which moves it to the paid tier, where Google does not use prompts or responses to improve its products; it has a $2 spend cap.
  A copy of this folder starts on whatever plan its own project uses.
- **EEA, Switzerland and the UK.** The Gemini terms allow only Paid Services for users there. The Remote Config parameter
  `cloud_summary_allowed` serves `false` in those countries, and the code default is `false`, so a failed or slow fetch also
  means no cloud. The region is decided by Google from the request (IP address), so it is a best effort, not a guarantee.
- **The browser's own extensions** can read the page like any other page. The module cannot prevent that.

### Hardware for the on-device model

From Chrome's [Prompt API](https://developer.chrome.com/docs/ai/prompt-api) documentation: desktop Chrome on Windows 10 or 11,
macOS 13 or later, Linux, or a Chromebook Plus; at least 22 GB free on the profile's drive; a GPU with more than 4 GB of video
memory, or a CPU with 16 GB of RAM and 4 cores; an unmetered connection for the download. Not on Android or iOS (those phones use
the basic mode). Chrome removes the model if free space falls low, and the strip then offers the download again.

Measured on the owner's laptop (Chrome 157, Ubuntu, Intel Iris Xe, 16 GB RAM): classification about 2 s in English and Spanish;
an on-device summary 6.5 s (15 s the first time).

## Configuration

**`firebase-config.local.json`** (development) and **`firebase-config.production.json`** (the production build). Both git-ignored.
A production build bundles only the fields below and stops if the provider is not `recaptcha-enterprise` (`build/publicConfig.ts`).

| Field | Meaning |
|---|---|
| `firebase.apiKey`, `authDomain`, `projectId`, `storageBucket`, `messagingSenderId`, `appId` | The Firebase web app's public config |
| `appCheck.provider` | `debug` (localhost only; refused anywhere else before any request) or `recaptcha-enterprise` (production) |
| `appCheck.siteKey` | The reCAPTCHA Enterprise (Fraud Defense) site key; required with `recaptcha-enterprise` |
| `backendUrl` | The default ContentBu address for Send (the owner can change it in Settings) |

**Remote Config** parameters (all optional; every value is validated and an invalid one gives the code default):

| Parameter | Default in code | Meaning |
|---|---|---|
| `model_name` | `gemini-3.5-flash-lite` | The cloud model of the cloud summary |
| `summary_instructions` | the literal instruction in `src/summary/prompt.ts` | The summary instruction |
| `cloud_summary_allowed` | `false` | The region switch |

To create the region condition: Firebase console, **Remote Config**, **Add condition**, rule **Country/Region** "is in" the EEA
countries (the 27 EU members plus Iceland, Liechtenstein and Norway), Switzerland and the United Kingdom. Give
`cloud_summary_allowed` the value `false` for that condition and `true` as the default value, then publish
([parameters and conditions](https://firebase.google.com/docs/remote-config/parameters/client)).

**In the browser** (`localStorage`): `pc.backend` (address), `pc.token` (token; Settings has a Clear button) and `pc.cloud`
(`on` or `off`, the answer to the cloud question). Nothing else is stored: no text, no Note, no verdict.

## Sending

The page sends to `POST <backend>/api/extension/captures` with a token labelled `extension`, issued by the ContentBu backend
(`python -m contentbu.token issue --business <id> --label extension`, see `apps/contentbu/backend/README.md`). A hosted page on
another origin needs that origin in the backend's `CORS_ALLOWED_ORIGINS`. Inside the PWA the module sends with the PWA's own token
instead.

## Hosting

`firebase.json` and `.firebaserc` here are for a copy of this folder on a site of its own (`npm run build:standalone`, then
`firebase deploy --only hosting` from this folder). They send a Content-Security-Policy that allows only this origin, the Google
endpoints the SDK uses, reCAPTCHA and the ContentBu backend; `no-store` for the page; `Referrer-Policy: no-referrer`;
`X-Content-Type-Options: nosniff`. A test checks the CSP against the endpoints in the installed SDK. In this repository the page
is served by the root `firebase.json` at `/private-capture/` (see `deploy/README.md`).

## Standalone: copy this folder to reuse it

Nothing in this folder points outside it: no import, path or setting reaches `../backend` or `../web`. The PWA depends on it
(`"private-capture": "file:../private-capture"` in `../web/package.json`), never the other way round. A backend test
(`../backend/tests/test_private_capture_standalone.py`) copies the folder to a temporary directory, type-checks it and runs its
tests there.

To reuse it: copy the folder, `npm install`, create a Firebase project with a web app, enable Firebase AI Logic with the Gemini
Developer API, turn on App Check (debug token for localhost, reCAPTCHA Enterprise for the hosted site), fill the configuration
file, and implement the ports in `src/ports.ts` (`SendPort` is the one that knows your backend). The core (`src/flow.ts`) has no
framework; `page/` shows it wired to plain DOM, and the ContentBu PWA wraps it in React.

## License

[Mozilla Public License 2.0](LICENSE), the same as the repository.
