# Private capture

Paste what you researched. An AI model **on your own computer** decides whether it is personal or about your business.
Personal text is dropped there and never sent. Only a business note you have read and approved goes to ContentBu.

Product line: *Personal things never leave your computer. Only what is about your business becomes content.*

Live: **https://contentbu.web.app/private-capture/** (the stand-alone page) and inside the ContentBu PWA (the Capture screen).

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
