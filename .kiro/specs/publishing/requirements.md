> **Note (16 Nov 2026):** this spec is history. The repository was reorganized after it was written: `skeleton/` became
> `agentbu/` (the base, Python package `agentbu`) and `apps/contentbu/` (the ContentBu app, package `contentbu`), and
> `apps/<industry>/` became `agentbu/industries/<industry>/` plus `apps/contentbu/industries/<industry>/`. Paths and module
> names below are the old ones. See `.kiro/specs/restructure/` for the mapping.

# Requirements Document

## Introduction

The **publishing** spec closes two gaps that block real use and the demo.

1. **Publish an approved post (Part A).** Today an approved post stays inside ContentBu. The owner selects the text by hand,
   finds the photo, opens the network and pastes. ContentBu still does **not** publish for the owner (no OAuth, no
   auto-posting). It makes the last step one tap: **copy** the Caption, **share** the photo and Caption through the phone's
   share sheet, **open** the network's place to post, then **mark the post as posted** with its public link.
2. **Switch businesses (Part B).** The PWA shows one business, fixed at build time (`VITE_BUSINESS_ID`), with one token in the
   browser. A person who runs two businesses, and anyone trying the demo, cannot switch. The device now keeps a list of
   businesses with one token each, a switcher in the header, and an optional list of public demo businesses declared by the
   deployment.

Source: `docs/publishing-brief.md` (the owner's architect) and the steering files `product.md`, `privacy.md`, `tech.md`,
`structure.md` and `testing.md`. Style follows the `hybrid-capture` and `construction` specs. Facts checked against official
documentation on 15 Nov 2026 are in `design.md` ("Facts checked"). The points where this spec disagrees with the brief, or where
the brief does not match what exists, are in **Questions** at the end of this file. The requirements follow the brief's
decisions in every case; where a question is open, the text says which assumption it uses.

## Out of Scope

- Publishing for the owner: OAuth, linking accounts, auto-posting, scheduling, reading a network's analytics.
- A calendar (the product brief's calendar is not part of this spec).
- Changes to idea generation, post generation, the rule checks or the cards. The checks stay as they are.
- Owner accounts, login, a server-side list of a person's businesses, token issue from the PWA (tokens come from the existing
  command line, `python -m contentbu.token`).
- Syncing the device's businesses between devices.
- Encrypting tokens in the browser. They stay in `localStorage` as today; Question 8 says why that is unchanged.
- A third language, or a language per business inside the PWA beyond the existing rule (Question 5).
- Editing or un-posting a post after "Mark as posted". `posted` stays a final state.
- Any new dependency. Part A and Part B use browser APIs and the libraries the web app already has.

## Glossary

- **Caption**: The text a post publishes: its texts in the post's language order, joined with one blank line. The API returns it
  as `caption` (the same text `contentbu.captions.compose_caption` builds and the length and number checks validate).
- **Approved_Compliant_Post**: A post with `status = "approved"` and `deterministic_compliant = true`.
- **Publish_Panel**: The block on the Post View with Copy caption, Share, Open the network, Download photo and Mark as posted.
- **Publish_Actions**: Copy caption, Share and Open the network (the three actions that hand the Caption out of ContentBu).
- **Network_Data**: What a style pack declares per network, in addition to its name and length limit: `open_url` (where to
  post), `text_param` (the query parameter that carries prefilled text, or empty when the network takes none) and
  `post_domains` (the domains a public post link may be on). The skeleton names no network (K9).
- **Prefill_Link**: The Open link of a network whose `text_param` is set: `open_url` with the Caption in that parameter.
- **Paste_Link**: The Open link of a network whose `text_param` is empty: it opens `open_url`, the Caption has been copied,
  and the screen says "Caption copied: paste it there".
- **File_Share**: Sharing a file and text through the Web Share API level 2: `navigator.share({ files, text })`, offered only
  where `navigator.canShare({ files })` is true.
- **Posted_Link**: The optional public link of a published post that the owner pastes when marking it posted.
- **Allowed_Posted_Link**: A string that parses as an `https` URL with no credentials, no port other than the default, an ASCII
  host, and a host equal to, or a subdomain of, one of the network's `post_domains`.
- **Device_Businesses**: The list kept in this browser: for each business its `id`, `name`, `industry` and its `pwa` token.
- **Current_Business**: The business the app is showing. It is kept on the device. When none is chosen, `VITE_BUSINESS_ID`.
- **Business_Token**: A token with label `pwa` (capture spec). The PWA holds one per business.
- **Token_Check**: `GET /api/me`: with a `pwa` token it returns only that business's `id`, `name` and `industry`.
- **Demo_Business**: A business whose id the deployment lists in `PUBLIC_DEMO_BUSINESS_IDS`. `GET /api/demo-businesses` returns
  its `id` and `name` and nothing else.
- **View_Only**: A business shown on a device that holds no token for it. Reads work (they are open); writes are refused by the
  server and the app says so.

## Requirements

### Requirement 1: Only an approved, compliant post can be published (Part A, P1)

**User Story:** As the owner, I want the copy, share and open actions to appear only when the post is ready, so that I never
publish something that failed a check or that I have not approved.

#### Acceptance Criteria

1. THE Publish_Actions SHALL be offered if and only if the post is an Approved_Compliant_Post. They SHALL NOT appear for a
   `draft`, for a `posted` post, for an `approved` post whose `deterministic_compliant` is false, or while the post is loading.
2. Editing an approved post SHALL send it back to `draft` and through the checks, as today (`apply_post_edit`). The Publish_Actions
   disappear with the status; the owner approves again.
3. THE decision SHALL be one pure function (`publishOffer(post)`) used by the screen, so the rule exists once. A property test
   (P1) SHALL check it over every post status, every compliance value and every set of failed checks.
4. THE server SHALL refuse `mark posted` on an approved post whose `deterministic_compliant` is false (409 with the plain
   message of the failed checks), so the rule does not rest on the screen alone (Question 7).
5. A post whose photo is loading or failed to load SHALL NOT offer Share (Requirement 3.5); Copy and Open stay.

### Requirement 2: Copy the Caption (Part A.1, P2)

**User Story:** As the owner, I want one button that copies exactly what the post says, so that I can paste it into any network.

#### Acceptance Criteria

1. THE Publish_Panel SHALL have one **Copy caption** button. It writes the post's `caption` (from the API, not rebuilt on the
   device) to the clipboard and shows a visible confirmation (`role="status"`) in the language of the app.
2. WHEN the clipboard is not available or the write is refused (no `navigator.clipboard`, not a secure context, permission
   denied), THE panel SHALL show the Caption in a read-only text box with its text **selected** and a plain sentence telling the
   owner to copy it. The owner can always get the text.
3. THE text copied, shared or placed in a Prefill_Link SHALL equal the post's `caption` character for character. A property test
   (P2) SHALL check this for any texts and any language order, and the backend SHALL return a `caption` equal to
   `compose_caption(texts, languages)`, the string the checks validated.
4. THE `caption` SHALL be required in the web type of a post (the API always sends it). No code path SHALL join the texts again
   in the web app for publishing.

### Requirement 3: Share on phones (Part A.2)

**User Story:** As an owner on a phone, I want to share the photo and the Caption to the app I pick, so that I do not save the
photo and copy text by hand.

#### Acceptance Criteria

1. WHERE `navigator.canShare` exists and returns true for a probe image file (`{ files: [file] }`), THE panel SHALL show one
   **Share** button. WHERE it does not, THE button SHALL NOT be rendered (hidden, not disabled).
2. WHEN the owner taps Share on a post with a photo, THE app SHALL call `navigator.share({ files: [photo], text: caption })`.
   WITHOUT a photo it SHALL call `navigator.share({ text: caption })`.
3. THE photo SHALL be fetched when the Publish_Panel appears (not on the tap), so that `navigator.share` runs inside the tap's
   user activation (MDN: sharing needs transient activation; an awaited download can use it up).
4. WHEN the owner closes the share sheet without choosing (`AbortError`), THE app SHALL show nothing. WHEN sharing fails for
   another reason, it SHALL show a plain sentence and keep Copy and Open available.
5. WHILE the photo is loading, THE Share button SHALL be disabled with a short label; IF the photo fails to load, THE panel
   SHALL show the error with Try again and no Share button.
6. THE panel SHALL say, next to Share, that some apps ignore the text and that Copy caption is there for that case (Question 2).

### Requirement 4: Open the network (Part A.3)

**User Story:** As the owner, I want one link that opens the place where I post, with my text already in it when the network
allows that, so that I know what to do next.

#### Acceptance Criteria

1. THE pack SHALL declare, per network, `open_url` (an `https` URL), `text_param` (a query-parameter name, or empty) and
   `post_domains` (one or more host names). The loader SHALL refuse a network whose `open_url` is not `https`, whose `text_param`
   is set without an `open_url`, or whose `post_domains` hold anything but a lower-case host name. `GET /app` and
   `GET /networks` SHALL return the three fields.
2. THE panel SHALL show one link for the post's network, `target="_blank"` with `rel="noopener noreferrer"`, labelled "Open
   {network name}".
3. FOR a Prefill_Link, THE href SHALL be `open_url` with `text_param` set to `encodeURIComponent(caption)`. The screen says the
   text is already in the window.
4. FOR a Paste_Link, THE click SHALL copy the Caption (Requirement 2.2 applies when it cannot) and open `open_url`; the screen
   says "Caption copied: paste it there" (Requirement 2.1's confirmation, in that wording).
5. THE choice between the two links SHALL come only from the pack's data. The skeleton SHALL name no network (K9).
6. THE pack data SHALL match the networks' official documentation (design.md, "Facts checked"). A network whose documentation
   does not show a way to prefill text SHALL have an empty `text_param`.

### Requirement 5: Download photo and Mark as posted (Part A.4, A.5, P4)

**User Story:** As the owner, I want to say that I posted, and keep the link, so that ContentBu shows what went out and when.

#### Acceptance Criteria

1. THE Download photo link SHALL stay as it is.
2. THE panel SHALL have **Mark as posted**. It opens a short form with an optional field "Link to your post" and a Confirm
   button. Confirming with the field empty marks the post posted with no link.
3. `POST /api/businesses/{id}/posts/{post_id}/post` SHALL accept an optional body `{ "url": string | null }`. WITH no body or no
   url it behaves as today and also stores `posted_at`. WITH a url that is not an Allowed_Posted_Link it answers 422 `validation`
   and changes nothing.
4. THE check SHALL run on the server, with the network's `post_domains` from the pack, and SHALL be mirrored in the web app for
   a message before the request (same function shape, same tests). A property test (P4) SHALL check, for any string, that a link
   is accepted only if it is `https` and on a declared domain, on both sides.
5. THE validation SHALL reject: a scheme other than `https`; credentials (`user@host`); a port other than 443; a backslash, a
   space, a control character or any non-ASCII character; an empty host; a host that only ends with a declared domain without a
   dot before it (`evilx.com` for `x.com`); and a link longer than 2048 characters. A declared domain's subdomains are accepted.
6. THE table `content_posts` SHALL get `posted_at` (timestamp with time zone) and `posted_url` (text), both nullable. A migration
   SHALL fill `posted_at` from `updated_at` for posts already `posted`. The downgrade drops both columns.
7. `ContentPostOut` SHALL carry `posted_at` and `posted_url`.
8. THE Post View of a posted post SHALL show "Posted" with the date and, when there is one, the link (an `https` link with
   `rel="noopener noreferrer"`, passed through `safeHttpUrl` again). THE Idea Board SHALL show the same for the latest posted
   posts (Question 3).
9. THE web app SHALL send the Posted_Link only for the post's own network, never a link typed for another.

### Requirement 6: Strings (Part A.6, Part B.6)

#### Acceptance Criteria

1. EVERY new owner-facing string of both parts SHALL be in `i18n/en.ts` and `i18n/es.ts`, with the same keys and placeholders
   (the existing parity test). The new strings use the plain Spanish of the existing table (tú).
2. THE existing check "no owner-facing text outside the tables" SHALL pass with the new screens and components.
3. THE strings SHALL name no industry and no network (K9); a network's name comes from its `display_name`.
4. `docs/es-review.md` SHALL be regenerated by `skeleton/web/scripts/i18n-review.mjs`.

### Requirement 7: Add a business with its token (Part B.1)

**User Story:** As a person with two businesses, I want to paste a token and have the app learn which business it belongs to, so
that I do not type ids.

#### Acceptance Criteria

1. `GET /api/me` SHALL require a token with label `pwa` (`require_token("pwa")`) and return exactly `{ id, name, industry }` of the
   token's business. A missing, malformed, unknown or revoked token answers 401; a token of another label answers 403; the
   answers are the same as everywhere else (`AuthenticationError`, `ForbiddenError`). It takes no part in rate limits.
2. THE route SHALL return nothing else: no profile, no counts, no other business, no token data.
3. IN Settings, THE owner SHALL paste a token in a password field and press **Add business**. THE app calls Token_Check with that
   token, then adds `{ id, name, industry, token }` to Device_Businesses. A token that is refused shows the existing plain
   message and adds nothing. A token for a business already on the device replaces that business's token.
4. THE token SHALL be sent to `GET /api/me` and to nowhere else until it is stored; once stored it is sent only to routes of its
   own business (Requirement 9). THE token SHALL never be shown again: no masked form, no first or last characters, not in the
   list, not in a message (Question 6).
5. THE input SHALL be cleared after the request, whether it succeeded or not.

### Requirement 8: Switcher, removal and default (Part B.2, B.3, B.5)

**User Story:** As the owner, I want to see which business I am in and change it, so that I never post to the wrong one.

#### Acceptance Criteria

1. THE header SHALL show the Current_Business's name as a button. Tapping it lists the businesses of this device and the
   Demo_Businesses (Requirement 10), the current one marked. Choosing one makes it current, keeps the choice on the device, and
   reloads everything that depends on the business: `GET /app`, the language, the screens and every cached query.
2. WITH only one business available the button still shows the name but opens a list with that one entry and "Add a business" (a
   link to Settings), so the name is always visible.
3. THE business choice SHALL be kept in `localStorage`. WHEN the stored choice is not on the device and not a Demo_Business, it
   is ignored.
4. IN Settings, EACH business of Device_Businesses SHALL have a **Remove** button. Removing deletes its token from the browser
   and touches no server. Removing the Current_Business moves to the default (below), else the first remaining business, else
   the "no business" screen.
5. `VITE_BUSINESS_ID` SHALL be the default business when none is chosen, so existing setups keep working. A token saved under the
   old key (`contentbu.pwa-token`) SHALL be moved to the default business's entry the first time the app starts, and the old key
   removed. The migration needs no network: the entry's name is filled from `GET /app`.
6. WHEN there is no Current_Business and no default (no `VITE_BUSINESS_ID`, nothing chosen), THE app SHALL show a screen with
   the add-business form and the Demo_Businesses, not an error.
7. THE business a Device_Businesses entry points to SHALL show **View only** in the header when the device holds no token for it
   (Requirement 10.3).
8. WHILE the app switches, THE previous business's data SHALL NOT be shown under the new name: the query cache is cleared and the
   screens are remounted for the new id.

### Requirement 9: Tokens stay with their business (Part B.6, P3)

**User Story:** As the owner, I want to be sure a token of one business is never sent to another, so that one mistake cannot
write into the wrong business.

#### Acceptance Criteria

1. EVERY write request SHALL carry the token of the business in its own path, or none. THE API client SHALL be built for one
   business id and SHALL read the token for that id only; there is no global "current token" any more.
2. READS SHALL stay without a token, as today (`GET` never carries one).
3. THE token SHALL reach no route of another business, and `GET /api/demo-businesses` and `GET /api/me`'s only caller is the
   add-business form, with the candidate token.
4. A property test (P3) SHALL generate lists of businesses with tokens, and sequences of switches, adds and removals, perform
   requests through the real client with a fake `fetch`, and check that every request's `Authorization` header is the token of the
   business in the request's path, or absent.
5. A backend test SHALL check that a token of business A used on business B's route answers 404 on every protected route (the
   existing route registry covers this; the new routes are added to it).

### Requirement 10: Public demo businesses (Part B.4)

**User Story:** As a visitor trying the demo, I want to pick a demo business from the switcher, so that I can look around without
a token.

#### Acceptance Criteria

1. THE deployment SHALL declare demo businesses with the setting `PUBLIC_DEMO_BUSINESS_IDS` (comma-separated UUIDs; default empty).
   A malformed entry fails at startup with the name of the setting and no value.
2. `GET /api/demo-businesses` SHALL be open and return `[{ id, name }]` for the listed ids that exist, in the listed order, and
   nothing else. WITH the setting empty it returns `[]`. It SHALL list no other business, under any parameter.
3. THE switcher SHALL show the Demo_Businesses after the device's own. A Demo_Business is **View only** unless the device also
   holds a token for it (then it appears once, as the device's own).
4. THE app SHALL NOT call `GET /api/demo-businesses` when it cannot show the result in a screen, and a failure of it SHALL NOT
   break the switcher: the device's own businesses stay available.
5. NO endpoint SHALL list businesses to an anonymous visitor other than this one.

### Requirement 11: Quality bar and checks

#### Acceptance Criteria

1. THE property tests P1 to P4 are required (Hypothesis on the backend, fast-check on the web, as in `testing.md`).
2. EVERY screen of both parts SHALL have finished empty, loading and error states, phone first (390 px wide), in English and
   Spanish.
3. A phone-size check with Kiro's Playwright MCP SHALL cover both parts in English and Spanish, with **fictional businesses created
   and deleted by the check**, on ports this work chooses (not 8001, 5174, 5175 or 5191). It SHALL touch no real business and call
   no Nebius or Firebase service.
4. THE spec SHALL end with the full backend suite, the web tests and typecheck, and the private-capture tests all passing.
5. NO secret SHALL be written to the repository, a log or `docs/kiro-log.md`. `.env` is never read.
6. THE change SHALL be small: no new dependency, no new table, two nullable columns, two small routes.

## Questions

Points where this spec disagrees with the brief, or where a fact in the brief does not match the documentation or the repository.
The requirements above follow the brief; the assumption each question uses is stated.

1. **Only one of the four networks documents prefilled text by URL.** The brief suggests the pack says whether a network "accepts
   prefilled text by URL (for example a compose link with the text as a parameter)". Checked in the official documentation
   (design.md, "Facts checked"): X documents `text` on its Post web intent; Facebook's Share dialog takes a link (and a hashtag)
   and needs an app id, no free text; LinkedIn's share plugin takes a URL only; Instagram's documented flows take media only and
   have no web compose URL. Several unofficial LinkedIn compose URLs circulate; they are undocumented and are not used.
   *Assumption:* the pack for professional services declares a `text_param` for X only; LinkedIn, Facebook and Instagram are
   Paste_Links. Nothing is guessed.
2. **Instagram and other apps may drop the text of a share.** Instagram's documented "Sharing to Feed" passes an image or a video
   and no text. The brief's Share button therefore carries the Caption to apps that accept it and only the photo to ones that do
   not. *Assumption:* Share stays as the brief says; the panel tells the owner that Copy caption is there for the apps that ignore
   the text (Requirement 3.6). Share does **not** also copy the Caption: that would change the clipboard without being asked.
3. **The Idea Board shows only ideas with status `new`.** An idea becomes `used` when a post is generated, so a posted post is on no
   board today, and "the Idea Board and Post View show Posted with the date and the link" has no place on the board.
   *Assumption:* the Idea Board gets a short **Posted** section below the ideas (the latest 10 posted posts: network, first line of
   the Caption, date, link, and a link to the Post View). No new endpoint: `GET /posts?status=posted`.
4. **"Read-only unless the device holds a token" is already how the server works, but only for writes.** Every `GET` of a business is
   open (the public demo rule), so any business whose id is known can be read; `PUBLIC_DEMO_BUSINESS_IDS` only makes some of them
   *discoverable*. The brief's "an endpoint lists nothing to an anonymous visitor" holds; "read-only" is the server's 401 on writes.
   *Assumption:* the app shows a **View only** mark and a one-line notice, and keeps the existing 401 message (with the Settings
   link) when a write is tried. It does not hide or disable every write button on every screen: that would touch every screen for
   no gain in safety, because the server already refuses.
5. **"Reloads … the language" and the existing language rule.** Today the device's own choice of language wins over the business's
   `owner_language`, which is only the default. *Assumption:* the same rule applies after a switch: the language is resolved again
   for the new business (the device's choice if the owner made one, else that business's `owner_language`). The owner of two
   businesses in two languages who never chose a language on the device sees each in its own.
6. **The token is shown masked today.** `maskToken` shows the first and last four characters; the brief says the token is "never
   shown again". *Assumption:* the brief wins: Settings shows the business's name and "Token saved on this device", no characters
   of the token. `maskToken` is removed.
7. **`mark posted` does not check compliance today.** Only approving does. A post is approved only when compliant, and later checks
   (a source added to a capture) can only make it more compliant, so today the case cannot happen through the API. The brief says a
   post that fails a check never gets the Publish_Actions. *Assumption:* the server also refuses `mark posted` on a non-compliant
   approved post (a one-line guard, Requirement 1.4). It changes nothing for any post that can exist today.
8. **Tokens stay in `localStorage`.** The brief does not ask for more. A script injected into the PWA could read them. The app's CSP and
   dependencies are what protect them today, as before. Moving them to a more protected place is a separate decision.
9. **The Web Share API is not Baseline.** MDN lists `navigator.share`, `canShare` and file sharing as limited availability and
   secure-context only. The brief names iPhone Safari and Android Chrome. *Assumption:* feature detection decides, not the browser
   name; the Playwright check runs in Chromium and cannot show a real share sheet, so the share call is checked with a stub and a
   real phone check is left to the owner (design.md, "Manual checks").
10. **Ports.** The brief reserves 8001, 5174, 5175 and 5191. *Assumption:* this work uses **8201** (backend) and **5201** (web) and
    stops only the processes it starts.
