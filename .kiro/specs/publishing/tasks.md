> **Note (16 Nov 2026):** this spec is history. The repository was reorganized after it was written: `skeleton/` became
> `agentbu/` (the base, Python package `agentbu`) and `apps/contentbu/` (the ContentBu app, package `contentbu`), and
> `apps/<industry>/` became `agentbu/industries/<industry>/` plus `apps/contentbu/industries/<industry>/`. Paths and module
> names below are the old ones. See `.kiro/specs/restructure/` for the mapping.

# Implementation Plan: publishing

## Overview

Backend first (small, testable, and what the web depends on), then Part A on the web, then Part B, then the phone-size check.

1. **Pack network data and the posted link** (tasks 1 and 2): `Network` fields, the two packs, the link validator (P4), migration `0007`,
   `mark posted` with a link and the compliance guard.
2. **Business routes** (task 3): `GET /api/me`, `GET /api/demo-businesses`, `business_name` in `GET /app`.
3. **Part A on the web** (tasks 4 and 5): pure helpers (P1, P2, web P4), Publish_Panel, posted display, Idea Board section, strings.
4. **Part B on the web** (tasks 6 and 7): device store and the token-per-business client (P3), switcher, Settings, no-business screen.
5. **Phone-size check** (task 8) and **final checks and write-up** (task 9). **The plan stops after task 9 for the owner's review.**

All property tests P1 to P4 are **required**. Other tests are written inside the task they belong to. No test calls Nebius, Firebase or
any network. Tasks marked `*` are optional.

Working rules for every task:

- **Never read `.env`.** Settings come from the environment and `contentbu.config`. The test database comes from `TEST_DATABASE_URL`
  through `contentbu.config`.
- **Ports.** 8001, 5174, 5175 and 5191 belong to the owner. This work uses **8201** (backend) and **5201** (web). Start servers with
  `control_bash_process` and keep the returned id. **Stop only a process this work started**, by that id. If a port is in use, pick another and
  say which.
- **Fictional data only.** The phone-size check creates fictional businesses and deletes them (task 8); no real business is touched.
- **No secrets** in the repository, logs or `docs/kiro-log.md`. Tokens made for the check are throwaway and appear in no file under version
  control.
- Python runs from `skeleton/backend/.venv`; web tests use `npm test` (vitest `--run`) in the folder tested. The backend and
  private-capture test runs never overlap with the check server (they share the test database).
- **K9:** nothing under `skeleton/` outside tests names an industry or a network.
- **No new dependency.** If one turns out to be needed, stop and say why before adding it.

## Tasks

- [x] 1. Network data in the packs
  - [x] 1.1 `Network` fields and loader validation
    - Add `open_url`, `text_param`, `post_domains` to `Network` with defaults and `__post_init__` validation (design.md). Add them to `NetworkOut`;
      fill them in `GET /app` and `GET /networks`.
    - Tests `test_network_data.py`: defaults keep old calls valid; each invalid combination is refused (`http://` url, text_param without a url, bad
      parameter name, upper-case or dotless domain); both routes return the fields.
    - _Requirements: 4.1_
  - [x] 1.2 Declare the data in both packs from the documentation
    - `apps/professional-services/style/pack.py` and `apps/construction/style/pack.py`: the table in design.md ("What this decides for the packs").
      Only X has a `text_param`. Add a short comment in each pack naming the documentation page.
    - Tests: each declared network has an https `open_url` and at least one domain; only the X network prefills; the K9 scan still passes.
    - _Requirements: 4.1, 4.5, 4.6_

- [x] 2. Posted link and "mark as posted"
  - [x] 2.1 `is_allowed_posted_link` and P4 (backend)
    - `contentbu/posted_link.py` with the rules of design.md. Property test **P4** in `test_posted_link.py` (Hypothesis, at least 100 examples): generated
      strings from dangerous pieces plus real subdomains; the oracle is independent (scheme, userinfo, port and host by `urllib`, plus the ASCII rule).
      Example tests: `evilx.com`, `x.com.evil.com`, `https://x.com@evil.com`, `https://evil.com\@x.com`, `http://`, `https://x.com:8443`, uppercase
      scheme and host, trailing dot, space, unicode host, 2049 characters, no domains.
    - _Requirements: 5.3, 5.4, 5.5_
  - [x] 2.2 Migration `0007`, repository, schemas
    - Add `posted_at` and `posted_url` to `ContentPost`, the migration (backfill, downgrade), `transition_post_status(..., extra=...)`, and the two
      fields on `ContentPostOut`. Test: migration up and down on the test database; a posted post keeps `posted_at` and `posted_url`.
    - _Requirements: 5.6, 5.7_
  - [x] 2.3 `mark_posted` with a link, the guard, and the route
    - `MarkPostedIn`, `InvalidPostedLinkError` (422 `validation`, no value echoed), the compliance guard (409), the optional body on the route. Tests
      `test_mark_posted_link.py`: no body works as before and stores `posted_at`; a good link is stored; each bad link answers 422 and leaves the post
      `approved` with nothing stored; a non-compliant approved post answers 409; another business's post is 404; a second call is 409.
    - Property **P1 (server side)**: for every post status and compliance value, `mark posted` succeeds exactly for approved and compliant.
    - Property **P2 (server side)**: for generated texts and language orders, the API's `caption` equals `compose_caption(texts, languages)`.
    - Update `route_registry.py` (the existing entry stays without a body; it already covers the route's authentication).
    - _Requirements: 1.4, 2.3, 5.3, 5.7_

- [x] 3. Business routes
  - [x] 3.1 `GET /api/me`
    - `PWA_TOKEN_AUTH = require_token("pwa")`; `MeOut`; the route. Tests `test_me_and_demos.py`: 401 for no, malformed, unknown and revoked tokens; 403 for
      `mcp` and `extension` tokens; 200 with exactly `{id, name, industry}` for a `pwa` token; a deleted business is 404. Add it to the route
      registry's token-scoped list.
    - _Requirements: 7.1, 7.2_
  - [x] 3.2 `PUBLIC_DEMO_BUSINESS_IDS`, `GET /api/demo-businesses`, `business_name`
    - Setting, `AppLimits.public_demo_business_ids`, route, `AppSetupOut.business_name`. Tests: empty setting gives `[]`; listed ids in order with `{id, name}`
      only; a missing id is skipped; an invalid setting fails at startup without printing the value; no query parameter changes the list; the route is
      open. Update `config.py`'s table and `skeleton/backend/README.md`.
    - _Requirements: 10.1, 10.2, 10.5_

- [x] 4. Part A web: helpers, properties, strings
  - [x] 4.1 Types, client and `src/publish.ts`
    - Add the new fields to the web types (`caption` required), `api.listPosts`, `api.markPosted(postId, url?)`, and `publish.ts` (design.md).
    - Tests `publish.test.ts` with fast-check: **P1** on `publishOffer` for every status, compliance and failed checks; **P2** that `openTarget`'s
      decoded text, and the text handed to `shareDataFor`, equal the caption for any texts (including `&`, `#`, `%`, emoji, newlines, `?` already in
      `open_url`); web **P4** against an independent `URL`-based oracle, with the same dangerous pieces as the backend.
    - _Requirements: 1.3, 2.3, 2.4, 4.3, 5.4_
  - [x] 4.2 Strings, English and Spanish
    - `publish` and `businesses` sections in `en.ts` and `es.ts` (Spanish in the existing plain style, tú), the `errors` keys that are needed, then
      regenerate `docs/es-review.md`. The parity and no-text-outside-tables tests pass.
    - _Requirements: 6.1, 6.2, 6.3, 6.4_

- [x] 5. Part A web: screens
  - [x] 5.1 `PublishPanel` and the Post View
    - Copy (with the selected-text fallback), Share (hidden where unsupported, photo fetched on mount, synchronous call), Open (prefill or paste),
      Mark as posted with the optional link, the blocked notice for an approved non-compliant post, `PostedInfo` for a posted post.
    - Tests `publish.test.tsx` (stubs for `navigator.clipboard`, `navigator.share`, `navigator.canShare`): P1 on the rendered screen (the three actions
      exist only for approved and compliant posts); copy calls the clipboard with `caption`; clipboard refused shows the selected text; share hidden
      with no `canShare`; share with a photo passes the file and the caption, without a photo the caption only; cancel shows nothing; Open href for X
      and the paste wording for the others; the paste link copies on click; mark posted with an invalid link sends nothing and names the domains; a
      valid link is sent; the posted view shows date and link. Existing Post View tests keep passing.
    - _Requirements: 1.1, 1.5, 2.1, 2.2, 3.1 to 3.6, 4.2 to 4.4, 5.2, 5.8, 5.9_
  - [x] 5.2 Idea Board "Posted" section
    - `PostedList` as in design.md, with loading, error and empty states. Tests: shows the latest posted posts with date and link; no section when none;
      error shows Try again.
    - _Requirements: 5.8_

- [x] 6. Part B web: device store and token per business
  - [x] 6.1 `src/devices.ts` and the client change
    - The pure functions, `loadDevice`/`saveDevice`, the legacy migration; remove `getToken`, `setToken`, `maskToken`; `createApi(businessId, tokenOf)`;
      `checkToken`, `listDemoBusinesses`. Update the existing tests that used the old functions.
    - Tests `devices.test.ts`: add, replace, remove, choose, resolve and switcher list; the legacy migration; unknown stored choice ignored.
      Property **P3** (fast-check, `businesses.test.tsx` or `devices.test.ts`): sequences of add, remove, choose and requests through the real client with
      a fake `fetch`; every `Authorization` is the token of the path's business or absent; reads carry none; `GET /me` carries only the candidate.
    - _Requirements: 7.4, 8.3, 8.5, 9.1 to 9.4_
  - [x] 6.2 `BusinessProvider`, switcher, Settings, no-business screen, view-only notice
    - As designed. `main.tsx` composes the providers and keys the tree by business id; the query cache is cleared on a switch. The header shows the
      name. Settings has Businesses on this device. `AppSetupProvider` stores `business_name`.
    - Tests `businesses.test.tsx`: add with a token calls `/me` then lists the business; a refused token adds nothing and shows the message; the field is
      cleared; the token is not in the page text; the switcher lists device and demo businesses, marks the current one, keeps the choice, remounts
      with the new id and a fresh `GET /app`; remove deletes the token and falls back; no-business screen; demo failure keeps the device list;
      view-only notice appears only without a token. `bundle.test.ts` still passes.
    - _Requirements: 7.3, 7.5, 8.1, 8.2, 8.4, 8.6, 8.7, 8.8, 10.3, 10.4_
  - [x] 6.3 Document the new settings
    - `skeleton/web/README.md` and `.env.example` (default business wording), `skeleton/backend/README.md` (`PUBLIC_DEMO_BUSINESS_IDS`, the new routes).
    - _Requirements: 8.5, 10.1_

- [x] 7. Checkpoint: tests so far
  - Run the backend suite, `npm test` and `npm run typecheck` in `skeleton/web`. All pass, and `test_k9_the_skeleton_names_no_industry` passes. Fix what
    broke before the browser check.

- [x] 8. Phone-size check with the Playwright MCP
  - [x] 8.1 Check data and servers
    - `scripts/publishing_check.py` (outside the skeleton, which the K9 scan keeps free of industry names) with `seed`, `serve` and `cleanup`: migrates the test database, creates fictional businesses
      (two English, one Spanish with a photo post, one public demo business with no token on the device), approved, draft and non-compliant posts,
      writes a git-ignored state file under `.local/publishing-check/`, serves the real app on **8201** with `PUBLIC_DEMO_BUSINESS_IDS` set and
      CORS off, with fake components (no Nebius call), and `cleanup` deletes everything it created. `vite.config.ts` reads `VITE_PROXY_TARGET`
      (default `http://localhost:8001`, so nothing changes for the owner). Web served by `vite --port 5201`.
    - _Requirements: 11.3_
  - [x] 8.2 Walk both parts at 390 px, English then Spanish
    - Part A: an approved post with the panel, copy confirmation, clipboard-refused fallback, share hidden (Chromium has no file share) and shown with a
      stub, X link with the text in the URL, a paste link with its message, mark posted with a bad link then a good one, Posted on the Idea Board.
      A draft and a non-compliant approved post show no actions.
    - Part B: add a business by token in Settings, switch from the header, remove one, view-only notice on the demo business, the switcher with one
      and with several entries, the no-business screen. Check the console for errors. Screenshots in `.local/screenshots-publishing/`.
    - Stop the servers this task started, run `cleanup`, and confirm the fictional businesses are gone.
    - _Requirements: 11.2, 11.3_

- [x] 9. Final checks, write-up, and stop for review
  - [x] 9.1 Full suites
    - Backend (`pytest`, whole suite), web `npm test` and `npm run typecheck`, private-capture `npm test` and `npm run typecheck`. Report the counts.
    - _Requirements: 11.4_
  - [x] 9.2 Write-up
    - `docs/kiro-log.md` entry "Publishing" (what was built, the facts checked with links, screenshots list, results, what the owner must try on a
      real phone). Update the Questions answered by the build (what was assumed). No secret, no token.
    - _Requirements: 11.5_
  - [x] 9.3 CHECKPOINT: stop and hand over to the owner
    - **Stop.** Summarize what is done, what differs from the brief (the Questions), and what needs the owner's decision or a real phone.

## Notes from execution

- **Property tests found two real bugs** in the first version of the posted-link check (percent-encoded host and `https:///host` accepted on the web side; a leading-dot host on both). Fixed on both sides; see `docs/kiro-log.md`.
- **Moved the check script** to `scripts/` at the repository root because the K9 scan reads everything under `skeleton/`.
- **Two existing tests** asserted the exact old shape of `GET /app` and `GET /networks`; they now assert the new fields.
- **Not done live:** the no-business screen and a real share sheet (Question 9).
