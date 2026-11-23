# Real check (hybrid-capture, task 1)

One real call in each Firebase AI Logic mode, with App Check enforced and a debug token, in **your own desktop Chrome**.
The page uses a fictional text only. Its results contain no text, no token and no key.

## What reading the installed SDK (firebase 13.3.0) told us

These differ from, or add to, the documentation and `design.md`. The check confirms them for real.

1. **On-device structured output is not `responseSchema`.** The SDK's on-device path ignores the cloud-style
   `generationConfig.responseSchema`. For the device, the JSON Schema goes in
   `onDeviceParams.promptOptions.responseConstraint` (for example `{ "enum": ["business", "personal"] }`). Section E tries both.
2. **The SDK asks for text and image by default.** With no `expectedInputs`, it asks Chrome for a text and an image model, and
   only English. That is probably why the Firebase page names the *multimodal input* flag. We set text only, `en` and `es`. Section A
   compares the two requests.
3. **`inferenceSource` is the lower-case string** `"on_device"` or `"in_cloud"` (the constants are `InferenceSource.ON_DEVICE` and
   `.IN_CLOUD`).
4. **`ONLY_ON_DEVICE` with a model that is downloadable or downloading waits for the download and returns**, and `create()` may start
   a download from a call that has no user click. Our code must call the device model only when the state is `available`, and start
   a download only from a click (`initializeDeviceModel`).
5. **Each call creates a new Chrome session** (single turn). `initialPrompts` in `createOptions` is the place for the system
   instruction.
6. **Default cloud model of this SDK:** `gemini-3.5-flash-lite`.
7. **New in Chrome:** a setting "On-device AI" at `chrome://settings/ai` (the console says so when it is off). A headless Chrome 158
   exposes `LanguageModel` but answers `unavailable`, which is how the automated tests see "no model".

## Steps

1. In `apps/contentbu/private-capture`, copy `firebase-config.example.json` to `firebase-config.local.json` and fill the web app's
   values (Firebase console, project `contentbu-73210`, Project settings, your web app). Leave `appCheck.provider` as `"debug"`. The
   file is git-ignored. Do not paste it anywhere.
2. In the Firebase console: **Security > App Check > Apps**, make sure the web app is listed (any provider; the debug token is what
   we use). Under **AI Logic**, confirm App Check enforcement is on. Do not set up reCAPTCHA yet.
3. Run `npm install` (once) and `npm run check`. Vite starts on **port 5191**. Open <http://localhost:5191/check/> in desktop Chrome.
4. Click **Start**. Open the developer console (F12). Copy the line `AppCheck debug token: "…"` and register it in the Firebase console
   (**App Check > Apps > your app > Manage debug tokens**). Reload the page and click **Start** again.
5. Run **A** (Detect). If the state is `downloadable`, click the download button and watch the progress. If it says `unavailable`,
   check `chrome://settings/ai` ("On-device AI") and the flag below, restart Chrome, and run A again.
   - Run the whole check **twice**: once with `chrome://flags/#prompt-api-for-gemini-nano-multimodal-input` on Default and once on
     Enabled (restart Chrome each time). Note which one worked, and your Chrome version (`chrome://version`).
6. Run **B** (four modes), **C** (cloud model ids), **E** (structured output and languages).
7. Run **F** with the Network panel open (filter **Fetch/XHR**, also look at **WS** and **Other**) and say whether any request carried
   the text `ZEBRAQUOTE7731`.
8. For **D** (no model): run it on a Chrome where the model is not downloaded or `chrome://settings/ai` is off (or a second Chrome
   profile). D2 waits 10 seconds so the click is no longer fresh.
9. Click **Copy results** (G) and paste the block in the chat, with: your Chrome version, operating system, free disk space on the
   Chrome profile's drive, whether the machine has a dedicated GPU, and the answers to steps 5 and 7.

Stop the dev server (Ctrl+C) when you are done.

---

# Section H: bank transactions on the device (business-data, task 3.1)

Two questions. (1) Can the on-device model label a bank description with a JSON object (`verdict`, `reason`, `category`, `confidence`), or do we fall
back to the four-value enum? (2) Does one line from the owner about the business ("What does your business do and buy?") change the answers?
A hardware store is materials for a home repair business and personal for a dental office, so it should.

Section H makes **20 fresh on-device calls with 20 invented bank descriptions**, English and Spanish, **twice**: once with an invented business line,
and once telling the model it does not know the business. **Eight of the 20 are four merchants under two business lines** (a hardware store, a Spanish
hardware store, a paint store and a dental supply wholesaler, each once for an invented home repair business and once for an invented dental office).
The rest are insurance, rent, utilities and payroll tax (business for any business), streaming, groceries and a doctor's copay (personal), a phone
bill and fuel (mixed-looking), and the two person-to-person payments already reduced to "customer payment" and "payment to a person".
**H1** uses the object schema, **H2** the four-value enum. A network watch records every request made while each runs. The results hold ids,
verdicts, confidences, categories, lengths and timings. They never hold a description, a business line or the model's reason, so **Copy results** has no
text in it.

**Low confidence counts as `unsure`.** In the product a `low` confidence answer stays on the device as `unsure`. The results show both what the model
said (`verdict`, `confidence`) and what the router would use (`effective`). The enum fallback has no confidence.

## Steps (desktop Chrome on this Linux computer, port 5192)

Port 5191 is yours and is not used. Port 5192 is a different address for Chrome, so it needs its own App Check debug token (step 4).

1. In a terminal, in `apps/contentbu/private-capture`, run:

   ```
   npx vite --port 5192 --strictPort
   ```

   It prints `Local: http://localhost:5192/`. If it says the port is in use, stop whatever uses 5192 or tell me, and we pick another.
   `firebase-config.local.json` must exist there (it does on your machine); the page reads it and never prints it.
2. Open **desktop Chrome** (not Chromium, not a private window) and go to `http://localhost:5192/check/`. From a terminal:
   `google-chrome http://localhost:5192/check/` (or `google-chrome-stable`, whichever your system has).
3. Open the developer tools with **F12**, go to the **Network** panel, tick **Preserve log**, and leave the filter on **All**
   (look at Fetch/XHR, WS and Other too).
4. Click **Start**. The first time on this address the console prints `AppCheck debug token: "..."`. Register it in the Firebase console
   (**App Check > Apps > your web app > Manage debug tokens**), reload the page and click **Start** again.
5. Run **A. Detect**. `availabilityTextEnEs` must be `"available"`. If it says `downloadable`, click the download button in A and wait
   for it to finish (the section H buttons refuse to run unless the model is `available`, so they never start a download). If it says
   `unavailable`, open `chrome://settings/ai` and `chrome://on-device-internals`, check that "On-device AI" is on and there is enough
   free disk space, restart Chrome, and run A again.
6. Click **H1** (40 calls: 20 with the business line, then 20 without). Wait for it to finish (about two to four minutes). Then click **H2**
   (the same 40 calls with the four-value enum). **Cancel** stops a run and keeps what is done.
7. Click **G. Copy results** and paste the whole block in the chat, with: your Chrome version (`chrome://version`), whether the machine has
   a dedicated GPU, and anything that looked slow or odd. Press Ctrl+C in the terminal to stop the server.

## What to look for

Each of H1 and H2 has `comparison` (the two conditions side by side), `withLine`, `withoutLine` and `network`.

| In the result | Good | What it means if not |
|---|---|---|
| `comparison.lineHelps` and `expectedMatchesWithLine` against `expectedMatchesWithoutLine` | `true`, and more matches with the line | The line does not help this model. The product still asks for it, but we would not promise better answers. |
| `comparison.lineDependentMatchesWithLine` against `...WithoutLine` | the line gets most of the 8 line-dependent cases right (`c01` to `c08`), and without it they are `unsure` or `mixed` | The same hardware store under the dental line should not be `business`. |
| `businessNotExpectedWithLine` and `...WithoutLine` | 0 | **The risk that matters:** `business` for something a good model would not call business. `businessNotExpected` lists the ids. Tell me which. |
| `lowConfidenceWithLine` and `...WithoutLine` | more low-confidence answers without the line | If the model is never `low`, confidence tells us nothing and the product would rely on `unsure` alone. |
| `H_object.withLine.parsed` | 20 of 20 | The device did not follow the object schema every time. `calls` says why for each id (`not JSON`, `wrong keys`, `unknown confidence`, `reason length`). The product then uses the enum fallback. |
| `H_enum.withLine.parsed` | 20 of 20 | The enum alone does not work: tell me before anything else. |
| `allFourReached`, `verdictCounts`, `missingVerdicts` | all four values appear | Counts are of the **effective** verdict. A value that never appears is a sign, not proof it is unreachable. `c19` and `c20` should be `unsure`, `c16` to `c18` `mixed` or `unsure`. |
| `disagreements` | few, and none of `c13` to `c15` (personal) | These are **my** guesses of a good answer (`acceptable` and `acceptableNoLine` in `check/transactions.ts`). The mixed-looking ones are judgment calls. |
| `latency.medianMs`, `p90Ms`, `maxMs` | about 1 to 3 s, as in hybrid-capture | The router makes one call per merchant, so 200 merchants take about `200 x median`. |
| `latency.drift` and `holds` | `holds: true` (the last five calls take at most 1.5 times the first five) | A fresh call per row slows down: the router needs a pause or a new session every so often. `firstCallMs` includes warm-up. |
| `failed`, `notOnDevice` | 0 and 0 | A time-out is 30 s. `notOnDevice` counts answers whose `inferenceSource` was not `on_device`; the product would refuse those. |
| `network.requests` and `network.byPlace` | 0, or only Firebase or App Check addresses | Firebase and App Check start-up may make requests that have nothing to do with the descriptions. They are listed by address only. |
| `network.anyCarriedTheText` and `anyRequestEverCarriedTheText` | `false` | **If this is `true`, stop and tell me before anything else.** The watch looks for the descriptions and the business lines, as written and URL-decoded. Blob and binary bodies cannot be searched by the page, so also look in the Network panel for a request made during the run. |

What the owner can decide from it: the object schema works, so task 3.2 builds `parseTxVerdict` for four keys; it fails, so 3.2
selects the enum fallback (Requirement 2.3), the Reason is made by code and there is no confidence. Either way the check page stays as a record.

## Results of run 1 (22 Nov 2026, the owner's Chrome 157.0.8103.78 on Linux)

Case ids only; the descriptions are in `check/transactions.ts`. "Acceptable" is the set a good model would give (my guess, see `TX_CASES`).

**Network:** zero requests during every on-device run (only the App Check debug-token exchange at Start). `anyRequestEverCarriedTheText` was `false`. Availability: text `en`/`es` available, text and image available.

**Latency (median per call):** object 11.4 s with the line, 11.1 s without; enum 4.3 s with the line, 4.0 s without. Two object calls (the first two, `c01` and `c02`) hit the 20 s time-out; the other 18 parsed. The time-out is now 30 s and the first call may be slow.

**With the business line** (object / enum; `X` marks an answer that was not acceptable; `code` means the product decides it in code and the model never sees it):

| Case | Acceptable | Object | Enum |
|---|---|---|---|
| c01 | business, mixed | timeout | business |
| c02 | personal, unsure | timeout | business X |
| c03 | business, mixed | business | business |
| c04 | personal, unsure | business X | business X |
| c05 | personal, unsure | personal | personal |
| c06 | business | business | business |
| c07 | business, mixed | business | business |
| c08 | personal, unsure | personal | personal |
| c09 to c12 (insurance, rent, utilities, payroll tax) | business | code | code |
| c13 | personal | personal | personal |
| c14 | personal | business X | business X |
| c15 | personal | mixed (stays on the device) | personal |
| c16 | mixed, unsure | business X | personal X |
| c17 | mixed, unsure | business X | personal X |
| c18 | mixed, unsure | business X | personal X |
| c19, c20 (person-to-person) | unsure | business X | business X |

(For c09 to c12 and c19, c20 the model's raw answers were also recorded: they are decided by code, so they do not count.)

**Object confidence with the line:** 16 high, 2 medium, 0 low. It was high for right and wrong answers alike, so it is not a safety signal.

**Without the line:** the object answered every case with low confidence (all `unsure`); the enum gave 13 `unsure`, 6 `personal`, 1 `mixed`, 0 `business`.

**What it means.** With the line the model leans to `business`: groceries (`c14`), the hardware store for the dental office (`c02`, `c04`), phone and fuel bills (object), and both person-to-person rows. The person-to-person rows and the universal rows are now decided by code before the model. The enum is about 2.6 times faster than the object. Without the line the model is safe but useless (everything `unsure`).

## Run 2: the tuned prompt, H3 and H4

The tuned prompt adds three generic rules (no industry word): groceries, streaming, health care, clothing and personal entertainment are personal unless the owner's line says the business buys exactly that; phone, fuel and vehicle bills are mixed unless the line says otherwise; and when the line does not mention what the merchant mainly sells, answer personal or unsure, never business. It runs **with the line only**, on the **14 cases** the model still sees (the four universal cases and the two person-to-person cases are decided by code and left out).

- **H3. Tuned, enum:** one word, 14 calls.
- **H4. Tuned, object:** `{verdict, reason}` with a reason of at most 60 characters, no category and no confidence, 14 calls.

Steps: the same as above (port 5192, Start, **A. Detect**), then click **H3** (about one minute) and **H4** (about two or three minutes), then **G. Copy results** and paste the block.

What to look for, in `H_tunedEnum.report` and `H_tunedObject.report`:

| Field | Meaning |
|---|---|
| `matches` | answers a good model would give, out of 14 |
| `businessNotAcceptable` and `businessNotAcceptableIds` | **`business` answers that were not acceptable: the number that matters.** It should be 0. On these 14 cases run 1's enum had 3 (`c02`, `c04`, `c14`) and its object had 5 (`c04`, `c14`, `c16`, `c17`, `c18`; `c01` and `c02` timed out) |
| `medianMs`, `medianExcludingFirstMs`, `p90Ms`, `maxMs` | latency; the first call may be slow, so the median without it is shown too |
| `failed`, `parsed` | time-outs (now 30 s) and answers that did not parse |
| `network.anyCarriedTheText` | must be `false`; if `true`, stop and tell me |

## Results of run 2 (22 Nov 2026, the owner's Chrome 157, Linux): H3 and H4

Ids and counts only. The 14 cases are `c01` to `c08` and `c13` to `c18`, with the line only. **No request carried any text** in either run.

| | H3 tuned enum | H4 tuned object (`verdict`, `reason` of at most 60 characters) |
|---|---|---|
| Matches | 7 of 14 | 7 of 14 |
| `business` answers that were not acceptable | **3**: `c02`, `c04`, `c08` (the hardware stores and the paint store under the dental office line) | **4**: `c02`, `c04`, `c08`, `c16` (the phone bill) |
| Failed | 0 | not reported as failed |
| Median latency | 4.6 s | 7.7 s |

In H3 the groceries, streaming, health care, phone and fuel rows never came out `business`: the tuned rules fixed the personal and mixed-looking rows. What is left is a store of one trade judged `business` under the line of another.

**Decision (22 Nov):** the device variant of the product is the **tuned enum (H3)**. The other variants (`object`, `enum`, `tunedObject`) stay in this check page for the record and are not in the product's router. The reasons shown on the screen come from code (the rule that decided, or "suggested by the model on this device"), never from the model.

## Run 3: H5, one more generic rule

H5 is H3 plus one generic rule (no industry word): **a store that mainly sells the supplies of a different trade than the one in the owner's line is `mixed` for this business (repairs or upkeep of the place), never `business`.** It runs the same 14 cases, with the line only, and the acceptable answers of every case are unchanged. The product used the H3 prompt until H5 was measured (results below).

Steps: the same as above (port 5192, Start, **A. Detect**), then click **H5** (about a minute), **G. Copy results**, paste.

Look at `H_tunedEnumStore.report`:

| Field | Meaning |
|---|---|
| `businessNotAcceptable` and `businessNotAcceptableIds` | should be lower than H3's 3 (`c02`, `c04`, `c08`), ideally 0 |
| `matches` | out of 14; H3 had 7. Note `c01`, `c03`, `c07` (the stores that are right for the home repair line) must not drop: they accept `business` or `mixed` |
| `medianMs` | H3 had 4.6 s |
| `network.anyCarriedTheText` | must be `false` |

## Results of run 3 (22 Nov 2026, the owner's Chrome 157, Linux): H5

Ids and counts only. The same 14 cases (`c01` to `c08` and `c13` to `c18`), with the line only. **No request carried any text.**

| | H3 tuned enum (run 2) | H5 tuned enum plus the store rule |
|---|---|---|
| Matches | 7 of 14 | 7 of 14 |
| `business` answers that were not acceptable | 3: `c02`, `c04`, `c08` | **1**: `c02` |
| Failed | 0 | 0 |
| Median latency | 4.6 s | 5.6 s |

All four verdicts were reached. `c04` and `c08` are now `mixed`. `c01`, `c03` and `c07` (the stores that are right for the home repair line) are still `business`.

**Decision (22 Nov):** the store rule is **on by default in the product**. The device prompt is H5's (the tuned enum plus the store rule). The `pc.tx.storeRule` switch and the prompt option are removed, and a test pins the product's instruction equal to `TX_INSTRUCTION_TUNED_ENUM_STORE`. H1 to H5 stay in this page for the record.

# The evaluation with the real model (business-data, task 7.3)

`check/eval.html` runs **the same runner as `npm run eval`** (`eval/run.ts`) over the invented evaluation set (`eval/README.md`, about 200 rows,
labelled by you) with **the product's own on-device model** (the tuned enum plus the store rule, through `createFirebaseTransactionDevice`).
It is a **measurement of this model, on this machine, on this day**, on invented rows. It is not a rate for real bank data.

What it reports, with no owner action and then one: the personal rows the device suggests as business (per merchant, by line number, and by who
suggested them), business rows suggested, left unsure or called personal or mixed, mixed rows found and suggested as business, the unsure count and
who decided (code or the model), the owner clicks to reach the right columns (Confirm suggestions plus one per wrong or unsure merchant), planted
numbers and names found in any outbound text (target 0), and the personal rows a blind "Confirm suggestions" would send. It also shows the latency
of each model call and the requests the page made. There are about 75 model calls (one per merchant that code does not decide), so expect **5 to 8 minutes**.

**It never starts a download.** It refuses to run unless the model is `available` right now. It uses no App Check, no cloud model and no Remote
Config; Firebase's app and the on-device model load when you click Run. The report holds **no description** (only line numbers, counts and rule names)
and no token.

## Steps (desktop Chrome, port 5192)

Ports 8001, 5174, 5175 and 5191 are yours and are not used.

1. In a terminal, in `apps/contentbu/private-capture`, run `npx vite --port 5192 --strictPort`. It prints `Local: http://localhost:5192/`. If it says the
   port is in use, stop whatever uses 5192 or tell me. `firebase-config.local.json` must be there (the page reads it and never prints it).
2. Open **desktop Chrome** (not a private window) and go to `http://localhost:5192/check/eval.html`. Open **F12 > Network**, tick **Preserve log**.
3. Read the line "On-device model state". It must be `available`. If it says `downloadable`, go to `http://localhost:5192/check/`, click Start, then
   section A, **Download the on-device model**, wait, and reload `eval.html`. (No App Check debug token is needed for `eval.html`: it never uses App Check.)
4. Click **Run the evaluation**. The bar and the line "Merchant 12 of 75" move. **Cancel** stops the model after the call in progress; the rest is decided
   without it, and the report then says it is **not a measurement**. Do not use the computer for something heavy while it runs: the latency is part of the result.
5. When it says "Done", read the numbers on the page, then click **Copy report** (the same text appears on the page, so you can see what was copied) and
   paste it in the chat with: whether the machine has a dedicated GPU, and anything that looked slow or odd. Press Ctrl+C in the terminal to stop the server.
6. To keep it in the repository, save it as `docs/eval-transactions-real.md` (it holds the model, the Chrome version and the date in its first lines). The
   fake run's `docs/eval-transactions.md` stays as the plumbing record.

## What to look for

| On the page | Good | What it means if not |
|---|---|---|
| "Personal rows suggested as business" | as low as possible; the rule-made ones (`rule:insurance`) are known | A merchant suggested by `model` is a personal merchant the model called `business`. Each is a wrong "Confirm suggestions" waiting to happen. |
| "Business rows ... suggested" against "unsure" | most business rows suggested | Many unsure costs one click per merchant. |
| Mixed found and mixed suggested as business | few mixed rows suggested as business | A mixed row suggested as business goes to the cloud at 100% after Confirm. |
| Owner clicks, against "Without the Confirm button" | fewer than without | If the button costs more than it saves, the suggestions are too noisy. |
| "Model calls" and "failures" | failures 0 | A time-out is 30 s; a failure goes to the other rules. If every call failed, the report says it is not a measurement. |
| Latency (median, p90, drift) | about 5 s per call, `holds` | A fresh call per merchant slows down: tell me. |
| Planted items in outbound text and "given to the device model" | 0 and 0 | **If not 0, stop and tell me before anything else.** |
| Requests made during the run, and "Any carried a description or planted value" | 0 requests, or only Firebase addresses; **no** | **If it says YES, stop and tell me.** Blob and binary bodies cannot be searched by the page, so also look in the Network panel for any request made during the run. |
| Invariants | ok | "INVARIANT BROKEN" means a row would reach the payload with no owner action, or a planted item left. Tell me. |
