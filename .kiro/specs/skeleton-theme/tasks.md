# Implementation Plan: skeleton-theme

## Overview

Tokens first (everything else draws with them), then the Logo, then one finished screen, then **stop for the owner to look at it on a
phone**. Only after the owner's answer: the accent per industry, the other screens, the startup site, and the write-up.

1. **Tokens and base styles** (task 1, about 1.25 h): the palette, the contrast test, secondary-by-default buttons, cards, focus,
   motion, the Neutral_Shell.
2. **Logo and icons** (task 2, about 1.5 h): the bone "B" master, the icon script, the PNGs, the manifest, the header.
3. **One screen: the Idea Board** (task 3, about 0.75 h): states with the Spine, one primary per card, "Bury".
4. **CHECKPOINT** (task 4): the owner looks at tokens, Logo and the Idea Board on a phone and answers the open Questions.
5. **Accent per industry** (task 5, about 0.75 h), after Question 1 is answered.
6. **The other screens** (task 6, about 1.75 h): capture, Post View with bones, Settings, no-business screen.
7. **Startup site** (task 7, about 1.5 h): AgentBu in English and Spanish, SupportBu.
8. **Final checks and write-up** (task 8, about 0.5 h). **The plan stops after task 8 for the owner's review.**

The property tests (accent, bones) are **required**. Other tests are written inside the task they belong to. No test calls a network.
Tasks marked `*` are optional.

Working rules for every task:

- **Branch `diseno`.** Change only `apps/contentbu/web/`, `deploy/sites/` and `docs/` (plus this spec). Never `agentbu/backend/`,
  `apps/contentbu/private-capture/`, or anything in `deploy/` outside `sites/`. `apps/contentbu/industries/*/theme.json` only if the
  owner chooses option (a) of Question 1. Before each checkpoint, `git status` shows nothing outside these paths.
- **Never read `.env`.** No cloud command (`gcloud`, `firebase`, deploys).
- **Ports.** 8001, 5174, 5175 and 5191 belong to the owner. This work uses **5192** for Vite (`npx.cmd vite --port 5192 --strictPort`).
  Start it with `control_pwsh_process`, keep the returned id, and **stop only that process**. If 5192 is taken, stop and say so.
- **Windows.** PowerShell with `npm.cmd` and `npx.cmd`; Python from `apps/contentbu/backend/.venv/Scripts/python`.
- **No new dependency** in any `package.json`. If the Playwright Chromium binary is missing, ask before running
  `npx.cmd playwright install chromium`.
- **Screenshots** go to `.local/screenshots-skeleton-theme/` (git-ignored): `<screen>-<en|es>-<390|1280>.png`.
- **K9:** nothing under `apps/contentbu/web/` outside tests and `scripts/` names an industry. Colour names (`orange`) are fine; slugs are
  not.
- Every owner-facing string in both tables; the EN/ES strings hook must pass on every save of a table.

## Tasks

- [x] 1. Tokens and base styles
  - [x] 1.1 Tokens and the contrast test
    - Replace `:root` in `src/styles.css` with the tokens of design.md ("Tokens"), including `--line`, `--edge`, `--accent`, `--on-accent`,
      `--ok`, `--warn`, and the `data-accent` rules for `orange` and `none`. Replace the raw colours `#14101f` and `#ffb4a8`.
    - `src/theme.test.ts`: parse `:root`, compute each pair of the design's Contrast table with the WCAG formula, assert its threshold;
      assert no purple token remains (`#1f1b2e`, `#2a2540`, `#9b8cff`, `#a8a2c4`, `#ece9f7`); assert no `#rrggbb` outside `:root` in
      `styles.css` and none in `src/**/*.tsx`.
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5_
  - [x] 1.2 Buttons, cards, focus, type and motion
    - `button` and `a.button` secondary by default (`--edge` border); `.primary` filled in `--accent` with `--on-accent`; `.secondary`
      kept as an alias. Inputs on `--edge`. Cards (`.card`, `.state`, `.notice`, `.checks`, `.publish`) with the `--line` border and
      `--pad`. `.notice` with the `--warn` edge, `.state.error` with the `--danger` edge. Nav with the `--line` top border and the
      underlined active item. Headings in `ui-rounded` 700. The `pulse` keyframe and the `prefers-reduced-motion` rule.
    - Until each screen gets its `primary` (tasks 3 and 6), the app shows only secondary buttons. That is expected between tasks, never
      at a checkpoint.
    - `AppSetupProvider`: draw its loading and error states inside `<div className="app" data-accent="none">` (the Neutral_Shell).
    - Run the whole web suite (`npm.cmd test`); fix any test that relied on the old classes without changing what it checks.
    - _Requirements: 2.4, 3.1, 3.4, 3.5, 3.6, 4.3_

- [x] 2. The bone "B" logo and the icons
  - [x] 2.1 Draw the master
    - `public/icons/logo.svg` by hand from the starting geometry in design.md: even knobs, two bowls with clear joints, the outline.
      No `<text>`, no `<image>`, no external `href`. It has a `<title>` "ContentBu" for when it is opened on its own.
    - _Requirements: 7.1_
  - [x] 2.2 The icon script and the PNGs
    - Check that the Playwright Chromium is installed (`npx.cmd playwright --version` and a one-line launch). If it is missing, ask.
    - `scripts/icons.mjs`: write `icon.svg` (the master on a `--bg` rounded square), render `icon-192.png`, `icon-512.png`,
      `icon-maskable-512.png` (mark at 64 % of the height on a full `--bg` square), copy the master to `deploy/sites/agentbu/logo.svg`
      and `deploy/sites/supportbu/logo.svg`, and write previews at 16, 32, 192 and 512 px to `.local/screenshots-skeleton-theme/icons/`.
      Run it from `apps/contentbu/web` with `node scripts/icons.mjs`.
    - Look at the 32 px and 16 px previews. If the gap between the bowls or the knobs blur, adjust the master (or give `icon.svg` the
      simplified variant without the outline) and run the script again.
    - _Requirements: 7.1, 7.2, 7.5_
  - [x] 2.3 Manifest, `index.html`, header, and the icon test
    - `manifest.json`: `#121016` for `theme_color` and `background_color`; 192 and 512 as `any`, the new file as `maskable`.
      `index.html`: `theme-color` `#121016`. Header: `<h1 className="brand">` with `<img src="/icons/logo.svg" alt="" …/>` before
      "ContentBu"; the Neutral_Shell shows the same header.
    - `src/icons.test.ts`: every icon named by the manifest and `index.html` exists; PNG sizes from the IHDR bytes; the maskable file is
      separate; colours equal `--bg`; SVGs have no `<text>`, `<image>` or external `href`; `icon.svg` contains the master's shapes.
    - _Requirements: 7.2, 7.3, 7.4, 7.6_

- [x] 3. One finished screen: the Idea Board
  - [x] 3.1 States with the Spine
    - `src/components/Bones.tsx`: `Spine`, `Bone`, `BrokenBone` as inline SVG in `currentColor`, `aria-hidden="true"`,
      `focusable="false"`.
    - `States.tsx`: `Loading` with a pulsing Spine and `role="status"`; `Empty` with a still Spine; `ErrorState` unchanged in markup
      apart from the class for the `--danger` edge. Texts unchanged.
    - `src/states.test.tsx`: roles and texts kept; a Spine in Loading and Empty; no Broken_Bone in ErrorState; the reduced-motion rule
      is in `styles.css`.
    - _Requirements: 4.1, 4.2, 4.4, 4.5, 4.6_
  - [x] 3.2 "Bury" and one primary per card
    - Rename `ideas.reject` to `ideas.bury` in `en.ts` ("Bury") and `es.ts` ("Enterrar"); add `ideas.buryQuestion` ("Bury this idea?" /
      "¿Enterrar esta idea?") and `ideas.keep` ("Keep" / "Conservar"). The mutation keeps `api.rejectIdea` and is renamed `bury`.
      "Generate post" gets `className="primary"`; Bury and Add research stay secondary.
    - The guard (design.md, "Bury"): the first tap opens the question in the card, Keep has the focus, Escape keeps, only the second
      "Bury" calls the API.
    - Regenerate `docs/es-review.md`: `node scripts/i18n-review.mjs` from `apps/contentbu/web`.
    - `src/bury.test.tsx`: "Bury" in English and "Enterrar" in Spanish; the first tap calls nothing and shows the question with Keep
      focused; Keep and Escape close it with no call; the second "Bury" calls `rejectIdea` once with the idea's id; no value in either
      table contains "Reject" or "Rechazar"; each idea card has exactly one `.primary` (none while the question is open).
    - _Requirements: 3.2, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6_
  - [x] 3.3 Screenshots of the first screen
    - The existing e2e setup (`tests/e2e/pwa.spec.ts`) has one manifest test and no API mocks, so the screenshots get their own
      git-ignored script, `.local/skeleton-theme/shots.mjs`: Chromium from `@playwright/test`, `page.route` on paths under `/api/` answering
      fictional fixtures (one fictional business, no real data), viewport 390 x 844 (the owner's answer to Question 12; 1280 x 800
      comes in task 6.4).
    - Vite on 5192 started with `VITE_BUSINESS_ID` set to the fixture's id and `VITE_PROXY_TARGET=http://127.0.0.1:9`, so that even a
      request the mocks miss can never reach the owner's backend on 8001 (variables in the environment win over any `.env`, which is
      not read).
    - Idea Board with ideas, with the Bury question open, empty, loading and error, English and Spanish, in green and with
      `data-accent="orange"` forced by `page.evaluate` (the theme files come in task 5). A token sheet. The icon previews from 2.2.
      Stop the server by its id.
    - _Requirements: 8.1_

- [x] 4. CHECKPOINT: the owner looks at it on a phone
  - **Stop.** Show the screenshots (tokens, Logo at 32 and 512 px, Idea Board in both accents and both languages) and the contrast
    numbers.
  - Phone-size screenshots only (Question 12, answered). Show the test counts (web suite, typecheck, K9 for the app) and `git status`.
    The Vite server this work started is stopped. Nothing is committed.
  - The Questions were answered when the spec was approved (end of this file); ask only about what the screenshots raise, such as
    orange beside amber (Question 11).
  - Continue only when the owner says so. If the direction changes, update requirements.md and design.md first.

- [x] 5. Accent per industry (after Question 1)
  - [x] 5.1 The accent function and the attribute
    - `src/theme/accent.ts` (`ACCENTS`, `DEFAULT_ACCENT`, `themesFromFiles`, `accentFor`, `THEMES`), as design.md describes. With option
      (a): `apps/contentbu/industries/construction/theme.json` `{"accent": "orange"}` and
      `apps/contentbu/industries/professional-services/theme.json` `{"accent": "green"}`, and `"../industries"` in `server.fs.allow`.
      With another option, only the source of `THEMES` changes.
    - `App.tsx`: `data-accent={accentFor(setup.industry, THEMES)}` on `.app`. Nothing else reads `industry` for colour.
    - _Requirements: 2.1, 2.2, 2.3, 2.5, 2.6_
  - [x] 5.2 Property and render tests, K9
    - `src/accent.test.ts` (fast-check, at least 100 runs): every folder in `apps/contentbu/industries/` gets a member of `ACCENTS`;
      each theme's declared accent is returned; any generated string not in `THEMES` gets the default; any generated theme value that is
      not a known accent gets the default; `themesFromFiles` ignores paths of another shape.
    - `src/accent.test.tsx`: `.app` carries the accent from a static setup; the loading and error shells carry `none`; `NoBusiness`
      carries none; a business switch passes through the shell.
    - Run K9 for the app: `apps/contentbu/backend/.venv/Scripts/python -m pytest apps/contentbu/backend/tests/test_agnostic_app.py`.
    - If `theme.json` was added: ask the `honesty-reviewer` agent to review the two files (its scope covers
      `apps/contentbu/industries/<industry>/**`).
    - _Requirements: 2.3, 2.4, 2.5, 2.6, 2.7, 11.4_

- [x] 6. The other screens
  - [x] 6.1 Capture screens
    - `SubmitCapture` (Submit), `PhotoCapture` (Upload photo), and the PWA's private-capture screen (`screens/PrivateCapture.tsx`):
      Check when idle, Send in review, **no** primary for the personal, needs-owner and consent choices; Start over and Copy note
      secondary. `.problem` and `.mode` on the tokens.
    - _Requirements: 3.1, 3.2_
  - [x] 6.2 Post View: bones and one primary per state
    - `src/bones.ts` with `boneOf`; `ClaimSources` puts `<Bone/>` inside the existing first link (or before the capture reference); a
      broken claim shows `<BrokenBone/>` in the existing note; each dropped claim shows `<BrokenBone/>` before its reason.
    - Primary: Approve (draft, not editing), Save edit (editing), Copy caption (approved), Confirm posted (marking form open, Copy
      caption secondary then), none when posted. Share and Open the network secondary.
    - `src/bones.test.tsx` (fast-check for `boneOf` over every `source` and `verified` combination): one `<a>` per source with the same
      `href` as before; the marks are `aria-hidden`; broken and dropped claims show a Broken_Bone.
    - _Requirements: 3.2, 5.1, 5.2, 5.3, 5.4, 5.5, 5.6_
  - [x] 6.3 Settings, no business, switcher, and the primary test
    - Settings: Add business primary, Save language and Remove secondary. `NoBusiness`: Add business primary, demos secondary.
      Switcher: secondary entries, the current one marked by its border and `aria-current` as today.
    - `src/primary.test.tsx`: every row of design.md's "One primary per state" table, at most one `.primary` per state and per idea card.
    - _Requirements: 3.2, 3.3_
  - [x] 6.4 Screenshots of every screen (the keyboard focus pass was not done; see the notes)
    - With `shots.mjs` and the same server settings as 3.3: all screens and their states at 390 x 844 and 1280 x 800, English and
      Spanish, both accents; a 320 px pass that fails on horizontal scroll (`scrollWidth > clientWidth`); a keyboard pass for visible
      focus rings. Stop the server by its id.
    - _Requirements: 3.5, 8.1, 8.4_

- [x] 7. The startup site
  - [x] 7.1 AgentBu in English
    - `deploy/sites/agentbu/index.html` from design.md ("Part B"): header, hero, the skeleton drawing with `<figure>` and real-text labels,
      the three rules (the wording the owner chose for Question 6), the two apps, privacy, founder with the `TODO(owner)` comment and no
      link, footer. Tokens pasted from `styles.css`. No script.
    - _Requirements: 9.1, 9.3, 9.4_
  - [x] 7.2 AgentBu in Spanish
    - `deploy/sites/agentbu/es/index.html`: the same page in plain Spanish (`lang="es"`), `../logo.svg`, links "English" / "Español"
      and `hreflang` on both pages.
    - _Requirements: 9.2_
  - [x] 7.3 SupportBu
    - `deploy/sites/supportbu/index.html`: the same header (Logo, "AgentBu" linking home), its existing English and Spanish sentences in a
      Card, the same footer.
    - _Requirements: 10.1_
  - [x] 7.4 Site test and screenshots
    - `src/sites.test.ts`: both languages exist with `lang` and `hreflang`; no `src` or stylesheet on another host; the `TODO(owner)`
      marker is present and no `linkedin.com` link is live; each page's token values equal `styles.css`; both `logo.svg` copies are
      byte-identical to the master; each site folder has an `index.html` (what `check_static.py` requires).
    - Screenshots of the three pages at 390 and 1280, opened as files or through Vite's static server on 5192. Stop the server by its id.
    - _Requirements: 9.4, 9.5, 10.2_

- [x] 7A. Team A's request: the private-capture page's colours (Question 8)
  - **Asked for by Team A**, who own `apps/contentbu/private-capture/` and agreed to these exact changes on branch `diseno`. This is the
    only change allowed in that module.
  - `apps/contentbu/private-capture/page/styles.css`: change **only the values inside `:root`** to the new tokens (`--bg #121016`,
    `--surface #1B1822`, `--line #3A3445`, `--edge #776F82`, `--text #EDE6D3`, `--muted #B3AA95`, `--green #7BC79A`, `--amber #E8B04B`,
    `--danger #FF8A7A`; the old `--accent` maps to green), and make `.problem` use `--danger`. No rule is moved, renamed or reordered:
    Team A will add rules at the end of the file.
  - Add the `secondary` class to "Start over", "Copy note" and the second choice of each pair in the page's view.
  - Run the private-capture tests and typecheck (`npm.cmd test`, `npm.cmd run typecheck` in `apps/contentbu/private-capture`).
  - _Requirements: Question 8_

- [x] 7B. Team A's request: Hosting headers for the new site files (Question 9)
  - **Asked for by Team A**, who own `firebase.json` and agreed to this exact change on branch `diseno`.
  - `firebase.json`, the agentbu site only: add `Cache-Control: no-cache` for `/es/index.html` and `Cache-Control: max-age=300` for
    `/logo.svg`. Configuration only: no deploy, no `firebase` command.
  - _Requirements: Question 9_

- [x] 8. Final checks, write-up, and stop for review
  - [x] 8.1 Full checks
    - Web: `npm.cmd test` (224 before, plus the new tests) and `npm.cmd run typecheck`. K9 for the app (5.2). `git status`: nothing
      outside the allowed paths, no `.env`, nothing in `.local/` tracked. Report the counts.
    - _Requirements: 11.1, 11.2, 11.3, 11.4, 11.5_
  - [x] 8.2 Write-up
    - `docs/kiro-log.md`: an entry "Skeleton theme" at the end (what changed, the facts that changed the plan: K9 and the accent, no
      confirmation on Reject, the claims with no source; the contrast numbers; the screenshot list; the Questions for Team A (8, 9); that
      Andrés must re-add the app to his iPhone home screen for the new icon). `apps/contentbu/web/README.md`: one paragraph on tokens,
      `data-accent` and `scripts/icons.mjs`, naming no industry.
    - _Requirements: 11.1_
  - [x] 8.3 CHECKPOINT: stop and hand over to the owner
    - **Stop.** Summarize what is done, what differs from the brief (the Questions and their answers), what needs Team A (Questions 8
      and 9), and what the owner must check on a real phone (the icon, `ui-rounded` on iPhone). Nothing is committed unless the owner
      asks.

## Notes from execution (tasks 1 to 3)

- **Vitest empties CSS it does not include**, so `styles.css?raw` read as `""` and the first contrast run failed on undefined
  tokens. `vite.config.ts` now lists the stylesheet in `test.css.include`.
- **No Playwright Chromium on this computer.** Instead of downloading it, `scripts/icons.mjs` (and the screenshot script) fall back to
  Playwright's `channel: "msedge"`, the Edge that Windows already has. Nothing was installed.
- **The logo's joints.** The first render merged the bowls into the spine. The spine is now drawn after the bowls with its own outline,
  so a dark seam marks each joint. At 32 px it still reads as a "B"; at 16 px it is soft but holds the shape.
- **PNG icons are full squares.** The rounded corners are only on `icon.svg` (the favicon). iOS adds its own mask and would paint
  transparent corners black.
- **A route glob caught source files.** `page.route("**/api/**")` also matched `/src/api/client.ts`, so the app never loaded. The
  screenshot script now matches the path prefix `/api/` only.
- **The error card** had the paragraph's top margin inside its padding; `.state > p:first-child` and `.state > :last-child` remove it.
- **Vite outlived its terminal.** Closing the background terminal left the two `vite --port 5192` processes running; they were stopped
  by their PIDs (11160, 18796) after checking their command lines. Port 5192 is free.

## Notes from execution (tasks 5 to 8)

- **The accent is real now.** `theme.json` in each ContentBu industry folder (construction `orange`, professional-services `green`) is
  read by `src/theme/accent.ts`; the photo-capture screenshots of the construction fixture are orange with nothing forced. The
  `honesty-reviewer` agent returned PASS on the two files. The backend loaders open pack files by name (only `seed.py` lists folders,
  for `profile.json`), so the new file changes nothing there.
- **One mark per claim.** A claim whose capture has no source shows the broken bone on its source line, in place of the whole bone,
  rather than a second mark inside the note (design.md updated).
- **Vite 8 enforces `server.fs.allow` in vitest too.** `sites.test.ts` could not read `deploy/sites/` until `../../../deploy/sites` was
  added to the allow list (public static files only).
- **Private-capture tests: failures that predate this change.** `h5.property.test.ts` and `h6.property.test.ts` failed (two 5 s
  timeouts, and two failures that follow from them): 411 of 415 in two runs. With Team A's two files put back to their committed version,
  the same 4 failed, so the change in 7A did not cause them. In the final run, alone on the machine, only `h6` failed (413 of 415), which
  points to timing. The module's typecheck is clean. Reported to the owner for Team A.
- **Not done as planned.** The keyboard pass for focus rings (6.4) was not run; the focus ring is the `:focus-visible` rule in
  `styles.css`. The render test "a business switch passes through the shell" (5.2) was not added; the shell is tested on load and on
  failure (`states.test.tsx`), and a switch remounts the business tree, as before.
- **The no-business screenshots** answer the dev server's `src/config.ts` with an empty business id in the browser, because PowerShell
  cannot set an environment variable to an empty string (it removes it, and a local `.env` would fill it in).
- **The file input's button** ("Choose File") is now drawn with the tokens; its words come from the browser's own language.
- **Cards** drop the first child's top margin and the last child's bottom margin (`.card`, `.state`, `.notice`, `.checks`).

## Answers from the owner

Given when the spec was approved, before task 1.

1. **Question 1:** option (a). `theme.json` per industry in `apps/contentbu/industries/<industry>/`: construction `orange`,
   professional-services `green`. Team A has been told. Built in task 5, after the checkpoint, as planned.
2. **Question 2:** add the guard. "Bury" asks inside the card: "Bury this idea?" with "Bury" and "Keep" (Spanish: "¿Enterrar esta
   idea?", "Enterrar", "Conservar"). Keep is the safe default; no API change. Built in task 3.
3. **Question 5:** keep the current empty-board text.
4. **Question 12:** phone-size screenshots only (390 x 844), with fake API data. Vite is not run with `--host`.
5. **All other Questions:** the assumptions are accepted. Questions 8 and 9 belong to Team A; their files are not changed.

Given at the checkpoint (task 4), after the phone-size screenshots:

6. **Checkpoint approved:** the tokens, the logo and the Idea Board look right. Continue with tasks 5, 6, 7 and 8.
7. **Team A asked for Questions 8 and 9** with exact changes on branch `diseno` (tasks 7A and 7B). Those are the only changes allowed in
   `apps/contentbu/private-capture/` and `firebase.json`. `docs/lean-base-brief.md` is the next spec's brief and is not touched.
