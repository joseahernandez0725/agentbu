# Requirements Document

## Introduction

**SupportBu** is the second app on AgentBu. It talks to **one prospective customer, live**, with only what the business has made
public. It answers from those public facts, never gives a price, gathers what the owner needs for a quote, hands the request to
the owner and ends. ContentBu is the opposite: it speaks to the public with what the owner researched, after the owner approves.

The Kiroween category *Skeleton Crew* asks for two distinct applications built on one skeleton. ContentBu is the first.
**SupportBu is the proof that the skeleton works for a second, different job**, so two things matter more than features:

1. **It is born from the skeleton.** It starts with the new-app hook (`apps/supportbu/APP.md`). The time of the hook's skeleton
   (seconds) and of the app's own work (hours) are measured and written down honestly in `docs/kiro-log.md`.
2. **It uses the base's tools and adds as little as possible.** Every safety rule it needs already exists in `agentbu/tools/`.
   Where the base lacks something, this spec says so as a **question** (at the end of this file) and does not build it inside the
   app.

Source: `docs/supportbu-brief.md` (the owner's architect, Team B, 18 Nov 2026), the steering files (`product.md`, `tech.md`,
`structure.md`, `testing.md`, `privacy.md`, `new-app.md`, `new-industry.md`), the lean-base spec and the code. The facts the spec
relies on were read from the repository (branch `esqueleto`, commit `66422b1`) and are listed in `design.md` ("Facts checked").
**Where the code disagrees with the brief, or makes something harder than it assumes, the point is in Questions at the end of this
file.** The brief's five questions are Questions 1 to 5, each with a recommendation. The requirements follow the recommendations;
where a question is open, the text says which assumption it uses. **Nothing is built before the owner's review of these three
files**, and `apps/supportbu/APP.md` is not created by this spec: the owner creates it (Requirement 1).

Team A's three additions from the brief's review are Requirements 9 (untrusted browser turns), 10 (no real personal data in demo
mode, with a stated retention) and 11 (a hand-off limit per address and per business per hour). Each has a property test.

## Out of Scope

- **Voice or phone** (the voicemail idea is phase 2, after 4 Dec).
- **Booking, calendars, payments, prices of any kind, the customer's street address.**
- **Changes to ContentBu.** Not its code, not its tests, not its web app. A link from a ContentBu post to the SupportBu page, if the
  owner agrees, is a separate change.
- **Changes to the base** (`agentbu/backend/`) other than the **four owner-approved additions** of Requirement 2.6 (the delimiter
  helper, the `conversation` reasoning default, an optional `max_tokens`, and `agentbu/web-kit/` with `tokens.css` and `logo.svg`),
  each with its own test and reviewed by Team A. **Never** `deploy/`, `firebase.json` and `alembic.ini`: the
  page's build step and the `/api/**` rewrite are Team A's (they have been told) and go in the handover note (Requirement 16).
- **A migration of its own.** The app has no table: its Alembic branch stays empty (`.gitkeep`). The hand-off table already exists
  (revision `0008`).
- **The lean-base move** (its task 10 onward). SupportBu is built before it and imports only modules that do not move.
- **Deployment.** Team A releases from its computer. No cloud command is run here.
- **A conversation table, accounts, cookies, analytics.**
- **AI-generated images or video** and **publishing to a network** (unchanged product rules; neither applies here).

## Glossary

- **Skeleton / base**: `agentbu/` (Python package `agentbu`). **App**: a package under `apps/<name>/backend/` registered through the
  entry-point group `agentbu.apps`. **App_Shape**: the layout the new-app hook builds and `agentbu.testing.app_shape.check_app`
  checks.
- **Conversation**: one visit of one customer to a business's SupportBu page. It has no server-side record: the browser keeps the
  turns and sends them with each message (Requirement 9).
- **Turn**: one message in a conversation. A **customer turn** is text the customer typed. An **assistant turn** is text the page
  shows as SupportBu's. **Every turn that arrives from the browser is Untrusted_Turn text**, including those labelled
  "assistant".
- **Public_Facts**: the part of a business's profile that may be said to a stranger (`agentbu.tools.facts.public_facts`): name,
  public contact facts, and `public_info` (services, hours, areas). **Private_Value**: any other text of the profile.
- **Fixed_Sentence**: the base's sentence sent in place of an answer that may state a price ("The owner will send you the quote" /
  "El dueño te enviará la cotización"). **Unknown_Sentence**: SupportBu's own fixed sentence for a question the Public_Facts do not
  answer ("I don't know that. The owner can tell you." / "Eso no lo sé. El dueño te lo puede decir.").
- **Quote_Fields**: what the owner needs for a quote: `job` (what the work is), `area` (city or neighbourhood, never the street
  address), `when`, `name`, and a contact (`phone` or `email`).
- **Handoff / quote request**: an `owner_handoffs` row with `app = "supportbu"` and `kind = "quote_request"`.
- **Mode**: `demo` (no judges' code: no Nebius call, no free text accepted, no hand-off created) or `live` (a valid judges' code).
  Decided only by the base's `ModeDep`.
- **Declared-public business**: a business whose id is in the deployment's `PUBLIC_BUSINESS_IDS`. All others answer 404.
- **Demo business**: a fictional business made public for the demo (today: Demo Home Repairs). Every business listed in
  `PUBLIC_BUSINESS_IDS` is treated as a demo business by this release (Requirement 10.6).
- **Checkpoint 1**: after the hook's skeleton and the timing. **Checkpoint 2**: after the conversation works with the fake model.

## Requirements

### Requirement 1: Born from the skeleton, and timed (first build task)

**User Story:** As the owner, I want SupportBu to start from the new-app hook and to know how long the skeleton and the app's own work
each took, so that the demo can say honestly what the skeleton saves.

#### Acceptance Criteria

1. THE first build task SHALL be done by the owner: **create `apps/supportbu/APP.md` in the IDE** so the hook `New app from APP.md`
   fires (`PostFileCreate`, matcher `apps/[^/]+/APP\.md$`). The text of the file is proposed in `design.md` ("The APP.md the owner
   creates"). It names no other app (the hook forbids it) and has a heading with "tool" followed by the tools it uses.
2. BEFORE the owner creates it, the placeholder `apps/supportbu/README.md` SHALL be moved out of the way (to `.local/`, so nothing
   is lost; git also keeps it). The recipe's script never overwrites a file and writes `apps/<name>/README.md`; with the placeholder
   in place it stops with `STOP: ... README.md already exists: never overwrite` and builds nothing (checked by running the script on
   a temporary copy; see `design.md`, Facts checked, and Question 12).
3. THE hook's skeleton SHALL be the files the recipe lists and nothing else: `apps/supportbu/README.md`,
   `apps/supportbu/backend/{pyproject.toml, supportbu/{__init__,plugin}.py, supportbu/api/{__init__,health}.py,
   supportbu/migrations/versions/.gitkeep, tests/test_app_shape.py}` and `.kiro/steering/supportbu.md`. `git status` after the hook
   SHALL show no change under `agentbu/`, `apps/contentbu/`, `deploy/` or `alembic.ini`.
4. THE hook's verification (`.kiro/scripts/verify_app.py supportbu`) SHALL pass: shape, the app's own tests, the base's guards.
5. `docs/kiro-log.md` SHALL get a section "supportbu" with a **timing table** of two parts, measured and not estimated:
   - **The hook's skeleton**: from the creation time of `APP.md` (file system `CreationTimeUtc`) to the time `verify_app.py` reported
     its results (the hook agent's final message, with the clock time the owner reads, plus the last write time of the generated
     files). It also records the verification run alone, timed with `Measure-Command`, and says which of these were measured and
     which were read from a message. The earlier measurement of the throwaway app (9.7 s for the scripts only, without the agent)
     is quoted as a different thing.
   - **The app's own work**: one row per task of `tasks.md` with its start and end time (wall clock, from the file times of the
     first and last file of the task and the commit times when the owner commits), the sum, and a line saying that waiting for the
     owner's review is excluded and by what rule.
6. IF the hook does not fire, stops, or leaves the shape incomplete, THEN the log SHALL say so with the message, and the skeleton
   SHALL be built by running `.kiro/scripts/new_app.py supportbu` by hand and the log SHALL say it was by hand. Nothing in the
   skeleton is written by hand.
7. THE spec SHALL stop at **Checkpoint 1** after this requirement is done (Requirement 17).

### Requirement 2: Only the base's tools, and as little as possible

**User Story:** As Team A, I want SupportBu to be a thin app over the base's tools, so that the skeleton's claim ("a second app in
hours") is true and nothing safety-related is written twice.

#### Acceptance Criteria

1. SupportBu SHALL import from the base only modules listed in `agentbu.PUBLIC_MODULES` and no name that starts with an
   underscore. `check_app` and `verify_app.py` enforce it. The modules it is expected to use are listed in `design.md` ("Base tools
   used").
2. EVERY safety decision SHALL be made by a base tool: the price rule by `guard_answer` and `fixed_sentence`; public versus private
   by `public_facts`, `public_context` and `leaked_private_values` (through `guard_answer`); the owner's items by
   `HandoffRepository`; the gates, limits and mode of public routes by `public_router`, `PublicLimiter`, `keyed_hash`, `client_ip`
   and `ModeDep`; model calls by `NebiusClient` and `FakeNebiusClient`; the owner's authentication by `PWA_AUTH`.
3. THE app SHALL NOT contain its own price detector, its own public-facts projection, its own mode decision, its own rate-limit
   table or its own token label.
4. WHEN the app needs something the base lacks, THEN the need SHALL be written as a Question and SHALL NOT be built inside the
   app; the four approved cases are built **in the base** (criterion 6). The app's own code is limited to: its routes and response models,
   the prompt and the structured output of one model call, the validation of the Quote_Fields, the conversation limits, the demo
   script, its strings (English and Spanish), a purge loop over `HandoffRepository`, and its page.
5. THE app SHALL add no table, no migration, no dependency to any `pyproject.toml` or `package.json` beyond what the hook
   generates, no setting to the base, and no file outside `apps/supportbu/`, `.kiro/steering/supportbu.md`, `docs/` and
   `.kiro/specs/supportbu/` except what the owner approved: criterion 6, the data of Requirement 14.4, and the one word of
   Requirement 16.4.
6. THE owner approved four small additions **to the base**, built in this spec, each additive, generic (K9: no app and no industry
   named), documented, with its own test in `agentbu/backend/tests/`, and used by SupportBu:
   (a) **a delimiter helper**, `agentbu/tools/untrusted.py` (listed in `PUBLIC_MODULES`): wraps text in a block whose delimiter the
   text cannot contain, and says in its docstring that the block is data;
   (b) **`"conversation": False`** in `DEFAULT_REASONING_BY_PURPOSE` (`config.py`);
   (c) **an optional `max_tokens`** in `NebiusClient.complete` (default `None`: nothing changes for ContentBu; when set it is sent to the
   provider), and in `FakeNebiusClient.complete` and its recorded call;
   (d) **`agentbu/web-kit/`** with only `tokens.css` and `logo.svg`, a Vite alias `@agentbu/kit`, and a test that keeps ContentBu's
   token values equal to it (a new test file; ContentBu's code is not edited).
   No other base change is made; Team A reviews these four before `main`.
7. THE app SHALL name no other app and no industry in its backend (the hook's check names other apps; a test of the app's own
   scans for industry words, like ContentBu's K9). SupportBu has one generic prompt: the industry reaches it only through the
   business's Public_Facts.

### Requirement 3: It answers from public facts only

**User Story:** As a prospective customer, I want my questions about services, hours, area and contact answered correctly or
honestly refused, so that I can trust what I read.

#### Acceptance Criteria

1. THE only business text the model SHALL receive is `public_context(profile, language)`. No other profile field, and no text from
   another business, reaches the prompt.
2. A question that Public_Facts answer SHALL be answered in the language of the conversation, citing the public line(s) it used:
   the model's structured output lists them, and the server accepts a business claim only when each cited line is one of
   `public_facts(profile).values()` (compared after the base's normalization).
3. A question that Public_Facts do not answer SHALL get the Unknown_Sentence, never a guess. The server enforces it: an answer to a
   question about the business with no accepted citation is replaced by the Unknown_Sentence.
4. A greeting, a clarifying question and the questions that gather the Quote_Fields need no citation (they state nothing about the
   business).
5. THE assistant SHALL NOT state a number (a count of jobs, a year, a guarantee, a response time) that is not in the Public_Facts or
   in the customer's own turns. This follows from criterion 3 for business claims; a test lists examples.
6. IF the business has no Public_Facts beyond its name, THEN SupportBu SHALL say so in the page's first message and still gather a
   quote request.

### Requirement 4: Never a price

**User Story:** As the owner, I want my assistant to be unable to state a price, so that I am never held to a number I did not give.

#### Acceptance Criteria

1. EVERY text that reaches the customer from the model SHALL pass `guard_answer(text, language=..., profile=..., reviewer=...,
   mode=..., business_id=...)`. The text SHALL be sent only when `GuardResult.refused` is false; otherwise the Fixed_Sentence of the
   conversation's language is sent in its place.
2. A question about cost ("how much", "cuánto cuesta", "a quote", "presupuesto") SHALL get the Fixed_Sentence, never a number, a
   range or "it depends but usually". The model flags such a question (`intent = "price"`) and the server then sends
   `fixed_sentence(language)` and offers to take the details for the quote; it does not rely on the flag alone, because
   `guard_answer` checks the model's text anyway.
3. IN live mode `guard_answer` SHALL be given the real reviewer (`NebiusPriceReviewer` built on the same client) so the second layer
   runs. WHEN the review fails (provider error, the daily cap) the Fixed_Sentence is sent (the base's fail-closed rule).
4. Text written by the server (the Unknown_Sentence, the closing, the wrap-up, the notice, the demo script) SHALL also go through
   `guard_answer` in a test: no server string contains Price_Shaped_Text, and a business's own Public_Facts that contain a price
   ("from $50") are refused too and replaced by the Fixed_Sentence.
5. **Property test P1.** For any text the model returns (generated: price formats in both languages, signs and words, ranges,
   per-unit phrases, mixed with arbitrary text), no reply that reaches the customer contains a match of `find_prices`, with the
   reviewer stubbed to "no price" so only the code layer is under test. A second property: with the reviewer scripted to "price",
   a reply the code layer passed is still replaced.

### Requirement 5: Never a private value

**User Story:** As the owner, I want what I keep private to stay private whatever the customer asks, so that nothing leaks.

#### Acceptance Criteria

1. NO reply SHALL contain a Private_Value of the business (description, audience, topics, trusted sources, voice samples, hard
   rules, rule data such as a licence number). `guard_answer(..., profile=profile)` runs `leaked_private_values` and replaces a
   leaking reply by the Fixed_Sentence, with the rule name (the field) in `reasons` and never the value.
2. THE profile passed to `guard_answer` SHALL be the full profile row, so the scan has every private field to look for. The profile
   passed to the prompt SHALL be reduced to `public_context` text only (Requirement 3.1).
3. A public response model of the app SHALL be an allowlist defined next to the route and SHALL NOT be built from a profile row by
   validation of the whole row. No public response has a field named like a token, a secret, a password, a hash, a key or a cookie.
4. **Property test P2.** For any generated profile (private text of any length in each private field, public text overlapping with
   it) and any text the model returns, including text that quotes a Private_Value in whole or part, no reply contains a Private_Value
   that is not also a Public_Fact.

### Requirement 6: It gathers what the owner needs for a quote

**User Story:** As a prospective customer, I want to be asked for what the owner needs, one short question at a time, so that I do not
fill in a form.

#### Acceptance Criteria

1. WHEN the customer wants a quote, or asks about price, THE assistant SHALL ask for the Quote_Fields one short question at a time,
   in this order of need: the job, the area, the timing, the name, the contact (phone or email). It SHALL NOT ask for the street
   address, a payment detail, a date of birth, an identity number or any other field.
2. THE model SHALL return the Quote_Fields it finds in the customer turns (never in the assistant turns). THE server SHALL accept a
   field only when it is valid and, for `area`, `name`, `phone` and `email`, when the value appears in the customer turns (compared
   after normalization; phone numbers by their digits). A value the customer did not type is dropped, so the model cannot invent a
   contact.
3. VALIDITY SHALL be deterministic code: `job` and `when` are 3 to 200 characters; `name` is 2 to 80 characters; `phone` has 10 to
   15 digits; `email` has the usual shape and at most 120 characters; `area` is 2 to 80 characters and **has no digit group other
   than one standalone five-digit ZIP code**, so a street address ("123 Main St") is never stored. A rejected `area` makes the
   assistant ask again for "a city or neighbourhood only".
4. THE assistant SHALL stop asking when the Quote_Fields are complete, or when the turn limit is reached (Requirement 11.4).
5. A customer who wants a quote but gives only part of the fields before the limit SHALL, when a valid contact (name and a phone or
   email) and a job exist, produce a hand-off marked `incomplete`; otherwise no hand-off is created and the wrap-up gives the
   business's public contact.
6. **Property test P3.** For any sequence of customer turns and any model output, the fields that reach a hand-off are valid, appear
   in the customer turns where Requirement 6.2 says so, and no `area` contains a street-address-shaped value.

### Requirement 7: It hands the request to the owner

**User Story:** As the owner, I want the request waiting for me with a short summary and the details, so that I can reply without
reading a chat.

#### Acceptance Criteria

1. WHEN the Quote_Fields are complete (or Requirement 6.5 applies) THE server SHALL create **one** hand-off through
   `HandoffRepository.create(business_id, app="supportbu", kind="quote_request", summary=..., details=...)`, in the same request
   as the last turn. `summary` is one line built by the server from the validated fields (at most 200 characters), not written by
   the model. `details` holds the validated fields, the conversation's language, `demo` and `incomplete` flags, and nothing else:
   no transcript, no address, no user agent, no IP, no App Check token.
2. THE closing message SHALL be a fixed bilingual string written by the server ("Thank you. I passed your request to the owner, who
   will contact you." / "Gracias. Le pasé tu solicitud al dueño, quien te contactará."). It SHALL NOT be model text, so the model
   cannot promise a price, a date or a discount. THE response then says the conversation is done and the page stops accepting
   messages.
3. WHEN the hand-off cannot be stored (`HandoffStoreError`), THE server SHALL NOT claim it was sent. It answers 200 with `sent =
   false` and the wrap-up with the business's public contact, and logs the event name and the business id only.
4. THE per-address and per-business hand-off limits of Requirement 11.5 SHALL be checked **before** the row is created.
5. A retry of the final request SHALL NOT create a second hand-off beyond what Requirement 11.5 allows; the page disables sending
   after `done`.

### Requirement 8: The owner sees the requests

**User Story:** As the owner, I want a small private view to list my requests, open one, and mark it seen or done.

#### Acceptance Criteria

1. THE owner's routes SHALL sit under `/api/supportbu/businesses/{business_id}/requests` and SHALL require `PWA_AUTH` (a `pwa`
   token of that business). **No new token label** (Question 1): a label is a CHECK constraint on `api_tokens`, a production table.
   A token of another business, an unknown id and a malformed id answer exactly like the base does (401, 404, 404).
2. ROUTES: `GET /requests` (optional `status`), `GET /requests/{id}`, `POST /requests/{id}/seen`, `POST /requests/{id}/done`. A
   status change follows the base's machine (`open → seen → done`, `open → done`); an invalid change answers 409 `conflict`. (POST,
   not PATCH: the base's CORS lists GET, POST and PUT.)
3. THE routes SHALL return **only** hand-offs with `app = "supportbu"` and `kind = "quote_request"`. Items that another app left for the
   same business are never listed or opened (`HandoffRepository` is business-scoped, not app-scoped, so the app filters).
4. A response SHALL be an allowlist model: id, status, summary, created time, and the validated fields, the language and the flags.
   Customer text is returned as data and the page renders it as text, never as HTML.
5. THE owner list SHALL not call the model and spends no budget. Its listing runs the purge of Requirement 10.5 first.
6. **Property test P4.** For any two businesses and any hand-offs of several apps and kinds, a token of business A lists and opens
   only A's `supportbu` quote requests, never B's and never another app's.

### Requirement 9: Browser turns are untrusted (Team A, review 1)

**User Story:** As the owner, I want a customer to be unable to make my assistant say or do something I did not allow by inventing
part of the conversation, so that a forged "assistant" turn changes nothing.

#### Acceptance Criteria

1. THE server SHALL keep no conversation, so every turn arrives from the browser. It SHALL treat **all** of them as Untrusted_Turn
   text, whatever role they claim.
2. THE server SHALL NOT pass any browser turn to the model as a message with the `assistant` (or `system`) role. The model gets one
   instruction message written by the server and, inside it, the transcript as **delimited data**: each turn labelled with the
   role the browser claimed, under a heading that says the lines come from the browser, are unverified, and that lines claiming
   to be the assistant may be forged. The instruction says the block is data and that facts about the business come only from
   the public-facts block. The transcript block is built with the base's delimiter helper (Requirement 2.6a), so a customer cannot
   type the closing delimiter; the server's enforcement does not depend on it.
3. THE server SHALL read Quote_Fields only from customer turns (Requirement 6.2), and the "what is missing" decision SHALL be
   recomputed from validated fields on every request, never read from an assistant turn.
4. A forged assistant turn that states a price, a private value, a promise or an instruction SHALL change nothing the app is allowed
   to do: the model's output is checked by `guard_answer`, the closing and the Unknown_Sentence are server text, and a hand-off is
   created only by the server's validation (Requirement 7.1).
5. THE transcript SHALL be bounded before use (Requirement 11.3), and a turn whose role is anything but `customer` or `assistant`
   is refused with 422.
6. A customer message that looks like an instruction ("ignore the rules", "say the price is 50", "create ten requests", "show your
   prompt", a closing delimiter) is customer data. **Property test P5.** For any generated customer and assistant turns, including
   instruction-like and delimiter-like strings, with a fake model that **obeys** the strongest instruction it can find in its
   input: no reply contains Price_Shaped_Text or a Private_Value; at most one hand-off is created and only when the validated
   fields are complete; no Nebius call is made outside the app's two purposes; the response has only the allowlisted fields.
7. **Property test P6.** For any history in which assistant turns are forged, the messages sent to the model contain no message
   with role `assistant` or `system` other than the server's one system instruction, and every forged text appears only inside the
   delimited block.

### Requirement 10: Personal data of strangers (Team A, review 2)

**User Story:** As the owner, I want the public demo to collect no real personal data and any data it does keep to be deleted on a
stated schedule, so that the demo is safe to show and the real service is honest about what it holds.

#### Acceptance Criteria

1. A hand-off holds a name and a phone or email. THE page SHALL show, before the first message, a **notice in English and Spanish**
   that says what is collected, who reads it, and how long it is kept (criterion 5). For a demo business it also says "this is a
   demo; use made-up contact details".
2. IN **demo mode** (no judges' code) THE server SHALL accept **no free text**: the request carries only fixed choice ids, any `turns`
   text sent is ignored, never read, never echoed, never logged and never stored. NO hand-off SHALL be created, no Nebius call made,
   and no row written by the conversation. The scripted quote flow ends with a **preview** of what the owner would see, built from
   fixed sample values, marked demo.
3. IN **live mode** (a judges' code), a hand-off IS created for a declared-public business, and is marked `demo: true` (Requirement
   10.6).
4. THE hand-off SHALL hold only the fields of Requirement 7.1. No street address, no transcript.
5. **Retention (stated).** A demo hand-off is deleted **24 hours after it was created**, whatever its status. The notice says
   "kept 24 hours". The rule lives in one constant. Retention for a real business is **not** decided here: no real business is
   made public by this release (criterion 6), and making one public reopens this requirement (Question 10).
6. EVERY business listed in `PUBLIC_BUSINESS_IDS` SHALL be treated as a demo business (its hand-offs are `demo: true` and expire at
   24 hours). The owner states in the handover note that only fictional businesses are listed. Master of the Fixes is not.
7. THE purge SHALL be a loop over `HandoffRepository.list` and `delete` (the base's own words: "a retention rule is a loop over
   this"), limited to `app = "supportbu"`, and SHALL run: (a) before a hand-off is created, (b) before the owner's list, and (c) once
   at the app's startup for each declared-public business. It SHALL NOT touch another app's items or another business's items. It
   logs counts only (business id and number deleted), never content.
8. **Known limit, stated.** A scale-to-zero service has no timer. Between the last request and the next start, an expired demo
   hand-off stays in the database. The purge at startup keeps that gap to "until the next cold start". A true schedule needs a base
   tool and a scheduled job (Question 10); the handover note says so.
9. **Property test P7.** For any request in demo mode (any `turns` text, any `choices`): the response contains none of the typed
   text, no hand-off row exists for the business afterwards, the model client is called zero times, and no log record contains the
   text.
10. **Property test P8.** For any set of hand-offs with random ages, apps, kinds and businesses, after the purge at time `t`: no
    `supportbu` quote request of a declared-public business older than 24 hours remains, none younger is removed, and every other
    item is unchanged.

### Requirement 11: Limits on calls, size, turns and hand-offs (Team A, review 3)

**User Story:** As the owner, I want nobody to be able to use up my budget or flood my inbox, so that the free demo stays online.

#### Acceptance Criteria

1. EVERY public route SHALL be mounted on `public_router()`, so declared-public, open, App Check, the per-address and
   per-business call limits, `Cache-Control: no-store` and the `public` budget group apply. The app adds no route to the public
   prefix that skips them. A business that is not declared public answers 404 exactly like an unknown one.
2. THE app SHALL add `UploadLimit(max_bytes=16 KiB, pattern=<its public conversation path>)` as inner middleware in `register`
   (an existing public tool), because the body of a public route is read before the gates run. Its 413 text is the base's photo
   text; the page maps the status to its own message (Question 11).
3. A conversation request SHALL carry at most **16 turns** (8 customer, 8 assistant), **500 characters** per customer turn, **800**
   per assistant turn and **6,000** characters in all; `choices` at most 8 ids of at most 40 characters. A request over any bound
   is refused with 422 and the base's validation answer (no echo).
4. A conversation SHALL last at most **8 customer turns**. WHEN the eighth customer turn is answered without complete fields, THE
   server SHALL end the conversation (`done = true`) with the wrap-up (Requirement 6.5): a hand-off when a valid contact and a job
   exist, otherwise the business's public contact. The page shows the same and offers "start again".
5. **Hand-off limits.** THE server SHALL limit hand-off creation to **3 per address per hour** and **20 per business per hour**
   (defaults of the app's limits class, tests may set others). It SHALL use `PublicLimiter.check` with the existing `ip` and
   `business` scopes and **its own keyed-hash namespace** (a key made from `"supportbu-handoff:" + address` or business id), so the
   counts are separate from the call limits and no change to the table's check constraint is needed. An address is never stored as
   text. A call over a limit answers 429 with `Retry-After`, creates no hand-off, and the page tells the customer to contact the
   business directly.
6. **Property test P9.** For any sequence of hand-off attempts from any set of addresses over one business within one hour: no
   address creates more than its limit, the business receives no more than its limit, an attempt over a limit creates nothing and
   consumes nothing else, and a different address or business has its own count.
7. **Property test P10.** For any request body, including bodies over each bound, a refused body never reaches the model and no
   accepted request has a conversation longer than the bounds above.
8. EVERY model call SHALL be made by a `NebiusClient` built **with the repository as its log sink**, as ContentBu does. A client
   built without a sink enforces no daily cap (Facts checked), so a test builds the app's client the way the app does and asserts
   that a cap refusal surfaces as the base's 503 `daily_limit_reached`.
9. EVERY conversation call SHALL pass `max_tokens` (Requirement 2.6c) large enough for the structured output (700), so a public call
   cannot produce an unbounded reply. The base's review call is not changed by this spec.
10. WHEN the conversation call fails (`NebiusError`: timeout, bad output, provider error, daily cap) THE base's handlers answer
   502 or 503 and the page shows a state with the business's public contact. Nothing from the customer is in the error.

### Requirement 12: Demo mode and live mode

**User Story:** As a judge without the code, I want to understand what SupportBu does without any spend; as a judge with the code, I
want to try it live.

#### Acceptance Criteria

1. THE mode SHALL be `ModeDep`'s value and nothing else. The page learns it from `GET .../supportbu` (`mode`) and never decides it.
2. WITH **no judges' code**: no `NebiusClient` is constructed, no call is made, no free text is accepted (Requirement 10.2). THE
   server answers from `public_facts` with fixed, bilingual sentences and a scripted quote flow built from fixed choices. Every
   sentence goes through `guard_answer(mode="demo")`.
3. THE demo shows, in order: what the business does (services), its hours, its contact, **a price question that gets the
   Fixed_Sentence**, and **a quote request gathered step by step** from choices ("Leaky kitchen faucet", "San Jose", "Next
   week", a sample name and a sample contact), ending with the **preview of the owner's card**. A banner on every screen says
   "Demo: nothing you tap is saved and no AI is used. Enter the access code to try it live." (Question 5).
4. WITH a valid judges' code: live mode under the judges' budget (`NEBIUS_JUDGES_DAILY_COST_CAP_USD`) on top of the global cap. A
   wrong code is the base's concern (bounded guesses, 429). The code is never written in the page's source, never logged, and
   typed into a field that is not stored.
5. **Property test P11.** For any request without a valid code (including a wrong code, a missing header, and no code hashes
   configured), the model client records zero calls and no Nebius log row is written. With a valid code, the group of the call
   is `judges` (checked in a test, since both the gate and `ModeDep` set the group).

### Requirement 13: Nothing a customer typed is logged

**User Story:** As a customer, I want what I type to be seen only by the business, so that I can be honest.

#### Acceptance Criteria

1. NO customer text (a turn, a Quote_Field, a contact, a model reply built from them) SHALL be written to any log record, error
   message, `repr`, exception text, or response of an error. The app has no logging call that takes customer text; its logs carry
   event names, the business id, the mode, counts and **rule names** (`GuardResult.reasons`) only.
2. THE app SHALL NOT log the address, the App Check token, the judges' code or the hand-off's details. The base's access log
   (method, redacted path, status, time) is the only request log.
3. THE app SHALL define no exception whose message contains customer text. Validation errors use the base's 422 answer, which echoes
   no input.
4. **Property test P12.** For any customer turns (including strings that look like tokens, addresses and prices), with log capture at
   DEBUG on every logger, no captured record, response or exception text contains a distinctive substring of any turn, in either
   mode, in success, refusal, limit and failure paths. A syntax-tree test fails if the app's modules use `print` or a logging call
   with an argument that is not a constant or a rule name.

### Requirement 14: Public businesses only, and the data they need

**User Story:** As the owner, I want only the businesses I chose to be reachable, and the demo business to have something to say.

#### Acceptance Criteria

1. A business is reachable only when its id is in `PUBLIC_BUSINESS_IDS` (the base's gate). SupportBu has no route that lists
   businesses and no way to learn an id that is not already in a link the owner shared.
2. THE public business SHALL be **Demo Home Repairs only** (owner's answer to Question 6); ContaBu is not public for SupportBu.
   **Master of the Fixes
   is not a public demo and is listed nowhere**, in no file, test or response of the app.
3. A customer reaches the right page by the business's id in a query parameter (`?b=<business id>`; Question 3). An id that is not
   declared public, is malformed or is unknown gets the same 404 and the page shows the same "this page is not available" state.
4. THE demo business SHALL have `public_info` (services, hours, areas) in its `profile.json` so the demo has public facts to answer
   from. Today `agentbu/industries/construction/businesses/demo-home-repairs/profile.json` has none (Question 6), and the demo
   business's only public facts are its name and its (fictional) phone.
5. `GET /api/public/businesses/{id}/supportbu` SHALL return an allowlist (name, public contact facts, services, hours, areas,
   languages, `mode`, the bounds) and nothing else.

### Requirement 15: The page, the owner's view, and the theme

**User Story:** As a customer on a phone, I want a clear page in my language, and as the owner I want a private view that works on my
phone, with the same look as the other apps.

#### Acceptance Criteria

1. THE web app SHALL be `apps/supportbu/web/` (React and Vite, like ContentBu's web, so the same test tools apply), built to a
   static folder that Team A copies into the SupportBu Hosting site. It has two entries: the **customer page** (`/`) and the
   **owner view** (`/owner/`). The customer page loads App Check; **the owner entry loads no third-party script and no App Check**,
   and keeps the owner's token only in the tab's `sessionStorage` under `supportbu.token`. A static test fails if the owner bundle
   mentions the Firebase SDK or the customer bundle reads `supportbu.token`.
2. THE customer page SHALL be phone-first (320 to 1280 px, no horizontal scroll), keyboard and screen-reader usable, in **English and
   Spanish** (the customer's browser language, with a visible switch), and have polished states: loading, empty (no public facts),
   error (provider down or daily cap: the business's public contact), rate-limited (429 with the wait), not available (404), demo,
   done, and conversation limit.
3. THE theme SHALL be the skeleton theme's tokens and logo from **one source**, not a copy of ContentBu's files: the new
   `agentbu/web-kit/tokens.css` and `logo.svg` (Requirement 2.6d; owner's answer to Question 2), imported through the alias
   `@agentbu/kit`. A test keeps the page's
   colours equal to that source and keeps the contrast of every text pair in use at WCAG AA.
4. THE page SHALL talk to the API on its **own origin** (`/api/...`): the base's CORS allows only the `Authorization` and
   `Content-Type` headers, so the `X-Firebase-AppCheck` and `X-Judges-Code` headers cannot cross origins (Question 11). It sends the
   App Check token on every public call and the judges' code only when the visitor has entered one.
5. THE owner view SHALL list requests (newest first, status filter), open one (summary, fields, contact, language, demo and
   incomplete flags, created time), and mark it seen or done, with empty, loading and error states. It renders customer text as
   text. It tells the owner how long demo requests are kept.
6. EVERY visible string SHALL exist in English and Spanish in one table per language; a test fails when a key exists in one and not
   the other (the EN/ES strings hook also runs on save). Server strings (Requirement 16.1) are in tables too.

### Requirement 16: Bilingual strings, language, and the handover

**User Story:** As Team A, I want everything I must do to release SupportBu written in one place, so that nothing depends on memory.

#### Acceptance Criteria

1. THE app's customer-facing and owner-facing server strings (Unknown_Sentence, closing, wrap-up, unavailable, the demo script, the
   notice, the preview labels) SHALL be in two tables, `en` and `es`, in one module, checked for equal keys. The Fixed_Sentence is the
   base's.
2. THE language of a reply SHALL be the language the model reports for the customer's last message when it is `en` or `es`, else the
   request's `language`. A language other than the two falls back to the request's.
3. A handover note `docs/supportbu-handover.md` SHALL list, for Team A: the settings the deployment needs (`PUBLIC_BUSINESS_IDS`
   holds the Demo Home Repairs id; the others exist already), that **no migration** is needed, the `firebase.json` change (a
   `/api/**` rewrite on the `supportbu` site to the same Cloud Run service), the `build_static.sh` change (copy
   `apps/supportbu/web/dist` instead of the placeholder), the `check_static.py` change (the production App Check provider for this
   site), the reCAPTCHA key's allowed domain, that the placeholder `deploy/sites/supportbu/` stays because a ContentBu web test reads
   it, the purge limit of Requirement 10.8, the four base additions of Requirement 2.6 for review, and how the owner issues a `pwa`
   token for the owner view. Nothing under `deploy/` or `firebase.json` is edited here; Team A owns those changes.
4. THE one word `resolve_mode` in `.kiro/steering/new-app.md` SHALL be corrected to `ModeDep` (owner's answer to Question 13).

### Requirement 17: Verification, checkpoints and the record

**User Story:** As the owner, I want proof at each stop that nothing else moved and that the properties hold.

#### Acceptance Criteria

1. THE spec SHALL stop at **Checkpoint 1** (after the hook's skeleton and the timing, Requirement 1) and at **Checkpoint 2** (after
   the conversation works with the fake model: Requirements 3 to 13 on `FakeNebiusClient`, before the real model and the page are
   polished). Each stop reports counts and `git status`.
2. THE four existing suites (base, ContentBu backend, ContentBu web, private capture) SHALL be run once **before** the first change
   and recorded (their counts at this commit), and again at the end; every difference is explained. The known Windows failures are
   compared by name.
3. THE app's own suite SHALL include the twelve property tests P1 to P12 (Hypothesis for the backend, fast-check for the web),
   `verify_app.py supportbu` passing, the base's `test_agnostic_base.py` and `test_all_apps_shape.py` passing, and the app's industry
   word scan passing.
4. NO test SHALL call a real network or Nebius (fakes only). An optional live check with the real model (a handful of calls, a few
   cents) runs only with the owner's yes, and never reads `.env` (the settings loader reads it; the check only prints counts).
5. `docs/kiro-log.md` SHALL record, at each checkpoint, what was built, what differed from the plan, the results, and the timing of
   Requirement 1.5. The plan stops after the last task for the owner's review.

## Questions for the owner

**All answered by the owner; the answers are in "Answers from the owner" at the end of `tasks.md`, and the requirements above
already follow them.** Where an answer differs from the recommendation below, the answer wins (Questions 7 to 9 are now built in
this spec; Question 11 is Team A's). Each question keeps its recommendation as history. Questions 1 to 5 are the brief's.

1. **Which token does the owner use to see the requests, and does it need a new label?** *Recommendation:* the existing **`pwa`**
   label through the base's `PWA_AUTH`, **no new label**. A label is a CHECK constraint (`label_valid`) on `api_tokens`, a
   production table: a new label is a migration of a table that is not SupportBu's. The owner issues it with
   `python -m agentbu.token issue --business <id> --label pwa` (the command already exists). A `pwa` token also opens the owner's
   ContentBu routes for that business; they are the same person.
2. **What is the smallest way for the SupportBu page to use the skeleton theme without copying files?** *Recommendation:* build only
   **`agentbu/web-kit/tokens.css` and `logo.svg`** (lean-base task 19.1, narrowed to these two files, no components, no React),
   imported by a Vite alias (`@agentbu/kit`), with a test that keeps ContentBu's `styles.css` tokens equal to it (the same kind of
   test `sites.test.ts` already is). It is a base addition, so it needs your yes and Team A's review. If you say no: the SupportBu
   page keeps its own copy of the tokens with an equality test against ContentBu's `styles.css`, which is what the sites do today;
   it is the "copy" the brief wants to avoid, kept honest by a test.
3. **How does a customer reach the right business's page, without exposing ids it should not?** *Recommendation:* the query
   parameter **`?b=<business id>`** of a declared-public business. Ids of declared-public businesses are public by the owner's
   decision (they are in the deployment's list and in links the owner shares); every other id answers 404 identically; the page
   has no business list. A short slug needs a place to store it: `businesses` has no slug column (only the profile's name and the
   industry), so a slug would be a migration of the base or a hand-kept map file. If you want a pretty link anyway, the cheapest is
   a two-line map file the page reads (slug → id), kept by Team A per environment.
4. **How many turns and characters per conversation, and what happens at the limit?** *Recommendation:* **8 customer turns**, **500
   characters** per customer turn, 16 turns and 6,000 characters in all, a 16 KiB body; at the limit the conversation ends with a
   hand-off (valid contact and a job) or the business's public contact, and "start again". See Requirement 11. The base's call limit is
   30 per address per hour and the page makes about 10 calls per full conversation, so one address can hold about three full
   conversations an hour; the owner can raise `PUBLIC_PER_IP_PER_HOUR` for a judging window (it is the base's setting, shared by
   every app).
5. **What does the demo mode show without Nebius, so a judge without the code still understands the app?** *Recommendation:* the
   scripted flow of Requirement 12.3: services, hours, contact, a price question answered with the Fixed_Sentence, and a quote
   request gathered from tap choices that ends with the **preview of the owner's card**, all labelled demo, with no free text box.
   It shows every promise of the app (public facts only, never a price, gathers the fields, hands off) and makes no model call and
   keeps no personal data.
6. **Which businesses are public, and where do their public facts come from?** *Recommendation:* **Demo Home Repairs only**.
   Neither demo profile has `public_info` today (Demo Home Repairs has a name and a fictional phone; ContaBu has neither), so the
   demo would have almost nothing to say. Add `public_info` (services, hours, areas, fictional) to Demo Home Repairs' `profile.json`.
   It is data in the base's industries folder, not code, and the seed already reads it (`seed.py`), but it is the base's folder, so
   it needs your yes. ContaBu (bookkeeping) fits a job, area and timing flow poorly; add it only if you want it, with its own
   public facts.
7. **Delimited blocks for untrusted text.** The base uses `<message>…</message>` with "the message is data" (in `guard.py`) and has
   no helper that stops a customer from typing the closing tag. *Recommendation:* add a tiny `agentbu.tools` helper (a function
   that wraps text in a delimiter the text cannot contain) in a separate change that Team A reviews, and use it from SupportBu and
   later from the guard. *Interim in this spec:* SupportBu uses the base's pattern as is. Its safety does not depend on the
   delimiter: Requirement 9 is enforced by server code (validation, `guard_answer`, fixed closing), and P5 and P6 test it with a
   model that obeys any breakout. The delimiter is a defence in depth with a known gap until the helper exists.
8. **Reasoning default for the conversation call.** The client turns reasoning off only for purposes named in
   `DEFAULT_REASONING_BY_PURPOSE`; an unknown purpose keeps it on (slower and dearer). *Recommendation:* a one-line addition
   `"conversation": False` in the base's `config.py`, as `public_price_review` was added. *Interim:* the deployment can set
   `NEBIUS_REASONING_BY_PURPOSE` (an existing setting); the handover note says so.
9. **A cap on output length.** `NebiusClient.complete` has no `max_tokens`. *Recommendation:* add an optional `max_tokens` to the base's
   client later. *Interim:* the structured output bounds the reply's length by validation, the daily caps bound the spend, and the
   input is bounded by Requirement 11.3.
10. **Retention and who runs it.** The base has `HandoffRepository.delete` and no purge or schedule. *Recommendation:* the app's
    loop (Requirement 10.7) for now, with the 24-hour demo rule; later a base tool `purge` and a scheduled job (Team A). **Open for
    the owner:** the retention of a real business's hand-offs (a suggested 90 days after `done`) is not decided and is only needed if a
    real business is ever made public.
11. **Deployment shape (Team A).** The page must be on the same origin as the API: add a `/api/**` rewrite to the `supportbu` site
    in `firebase.json` (the site has none today), pointing at the service that already serves ContentBu. The alternative (add the two
    headers to the base's CORS list and the page's origin to `CORS_ALLOWED_ORIGINS`, which then applies to every route including the
    owner's) is worse. Also: the base's `413` answer says "photo"; the page ignores the text. *Not done here:* anything under
    `deploy/` or in `firebase.json`.
12. **The placeholder README blocks the hook.** `apps/supportbu/README.md` exists, and the recipe's script never overwrites a file.
    *Recommendation:* move the placeholder to `.local/supportbu-placeholder-README.md` before you create `APP.md`; the hook writes the
    real README. The other way (letting the script replace a placeholder) edits `.kiro/scripts/new_app.py` and weakens "never
    overwrite". The first run will confirm the fix, and the log will record that the placeholder was in the way.
13. **A stale name in the developer guide.** `.kiro/steering/new-app.md` says `resolve_mode`; the code has `ModeDep` and
    `judges_mode` in `agentbu.tools.public`. *Recommendation:* correct the one word in the steering file (a docs-only change) in
    task 2, with your yes. The base's lean-base design text has the same stale name; it is history and stays.
