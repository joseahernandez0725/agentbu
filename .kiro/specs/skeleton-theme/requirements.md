# Requirements Document

## Introduction

The **skeleton-theme** spec replaces the purple ghost look of the first version with a **skeleton theme** that comes from the
product. AgentBu is the skeleton: the base that knows one small business. Each app is a **rib** attached to it (ContentBu today,
SupportBu next). Inside ContentBu, **bones are sources**: every claim of a post stands on a bone that links to where it came from,
and a claim with no source is a **broken bone**.

It covers two parts:

1. **The PWA theme (Part A, `apps/contentbu/web/`).** Design tokens, a per-industry accent, cards and buttons, themed empty,
   loading and error states, bones in the post view, "Bury" in place of "Reject", the cartoon bone "B" logo and the icons.
2. **The startup site (Part B, `deploy/sites/`).** `agentbu.web.app` becomes a one-page site in English and Spanish with the same
   tokens and logo; `supportbu.web.app` gets the same header, logo and footer.

Source: `docs/design-brief.md` (the owner's architect, Team B, decisions of 17 Nov 2026) and the steering files `product.md`,
`privacy.md`, `tech.md`, `structure.md` and `testing.md`. Style follows the `publishing` spec. The facts this spec relies on were
read from the repository (branch `diseno`, commit `728caf1`) and are listed in `design.md` ("Facts checked"), with the contrast
ratio of every token pair. The points where this spec disagrees with the brief, or where the code makes something harder than the
brief assumes, are in **Questions** at the end of this file. The requirements follow the brief's decisions; where a question is
open, the text says which assumption it uses.

## Out of Scope

- The base (`agentbu/backend/`), the private-capture module (`apps/contentbu/private-capture/`), the business-data work, and
  anything in `deploy/` outside `deploy/sites/` (`build_static.sh`, `check_static.py`, `firebase.json`). Team A works there. A
  change the theme would need in those places is written as a question (Questions 1, 8 and 9), never made.
- New features, routes, data or stored fields. The API, the stored idea status (`rejected`) and every route stay as they are.
- Changes to what any screen says, except "Reject" becoming "Bury" (Requirement 6).
- AI-generated images. The logo, the icons and the drawings are hand-made SVG.
- A web font, an icon library or any other new dependency. A dev script may use the tools the web app already has.
- Marketing claims that are not true today, numbers, customers, a founder photo or quote, or a LinkedIn URL (Requirement 9).
- A light theme. The theme is dark only, as today (`color-scheme: dark`).
- Deploying. Production is released by Team A.

## Glossary

- **Token**: A CSS custom property on `:root` in `apps/contentbu/web/src/styles.css` (for example `--bg`). Screens use tokens, never
  raw colours.
- **Token_Pair**: A foreground token drawn on a background token where the theme actually uses that combination (text on the
  background, the accent fill under its label, a control's edge on a card).
- **Text_Contrast**: WCAG 2.x contrast ratio of at least 4.5:1 (normal text). **UI_Contrast**: at least 3:1 (large text, control
  edges, focus rings, icons that carry meaning).
- **Accent**: The colour of the one primary action, the active navigation item, the focus ring and links. Default **green**;
  **orange** for an industry whose theme declares it.
- **Industry_Theme**: An optional file `apps/contentbu/industries/<industry>/theme.json` that names the industry's Accent
  (`{"accent": "orange"}`). The PWA reads it at build time; the PWA's code names no industry (K9). See Question 1.
- **Neutral_Shell**: What the PWA shows before `GET /app` answers: the app's frame with no Accent (bone instead), so no colour of
  another industry can show.
- **Primary_Button**: A filled button in the Accent. **Secondary_Button**: an outlined button. Every button is secondary unless it
  is marked primary.
- **Card**: A block on the Surface token with a 1 px decorative border and generous padding.
- **Spine**: The vertical bone of the logo with its knobs and no bowls. The motif of the empty and loading states.
- **Bone_Mark**: A small bone icon beside a claim's source. **Broken_Bone**: the same icon broken in two, beside a claim that has
  no usable source.
- **Bury**: The owner-facing name of discarding an idea (Spanish "Enterrar"). It calls the existing `POST .../ideas/{id}/reject`.
- **Logo**: The cartoon bone "B": a chunky dog-bone spine with two bent bones as the bowls, a thick dark outline and rounded knobs.
  The two bowls are the two apps.
- **Startup_Site**: `deploy/sites/agentbu/` (English `index.html`, Spanish `es/index.html`) served at `agentbu.web.app`.
- **Phone_Size** and **Desktop_Size**: viewports of 390 x 844 and 1280 x 800 CSS pixels.
- **Checkpoint**: The stop after the tokens, the Logo and one screen, when the owner looks at the result on a phone before the rest
  is built.

## Requirements

### Requirement 1: Design tokens that pass contrast (Part A)

**User Story:** As the owner, I want a calm, readable dark theme, so that ContentBu looks like a real product and every word is
easy to read on my phone in daylight.

#### Acceptance Criteria

1. THE `:root` of `styles.css` SHALL define these Tokens and no screen SHALL use a raw colour in their place: `--bg` `#121016`,
   `--surface` `#1B1822`, `--line` `#3A3445` (decorative borders), `--edge` `#776F82` (control borders), `--text` `#EDE6D3`,
   `--muted` `#B3AA95`, `--green` `#7BC79A`, `--amber` `#E8B04B`, `--danger` `#FF8A7A`, `--orange` `#F08A3C`, plus `--accent` and
   `--on-accent` (Requirement 2). The purple tokens of the first version SHALL be gone.
2. EVERY Token_Pair used for text SHALL meet Text_Contrast, and every pair used for a control edge, a focus ring or a meaningful
   icon SHALL meet UI_Contrast. The ratios are listed in `design.md` ("Contrast").
3. `--line` (1.58:1 on `--bg`) SHALL be used only for borders that identify nothing (Card outlines, dividers). Inputs, selects,
   Secondary_Buttons and other controls SHALL use `--edge` (Question 7).
4. A test SHALL read the Tokens from `styles.css`, compute the ratio of every Token_Pair in the design's table, and fail when one is
   under its threshold, so a later colour change cannot break contrast unnoticed.
5. THE colour of a meaning SHALL NOT depend on the Accent: passed checks stay `--green`, warnings `--amber`, failures `--danger`, in
   every industry. A meaning SHALL never be carried by colour alone; it keeps its words (and its icon where there is one).

### Requirement 2: One accent per industry, from one place (Part A)

**User Story:** As Andrés, owner of a construction business, I want ContentBu to use our orange, and as Jose I want ContaBu to stay
green, so that each business feels like its own.

#### Acceptance Criteria

1. THE Accent SHALL be decided by one pure function, `accentFor(industry, themes)`, from the `industry` that `GET /app` already
   returns and the Industry_Themes. Nothing in the base or the API changes.
2. THE result SHALL be set once, as `data-accent` on the app's root element (`.app`); CSS maps it to `--accent`. No screen SHALL
   read the industry to choose a colour.
3. AN industry with no Industry_Theme, an unknown industry, an empty industry, and a theme whose value is not a known Accent SHALL
   get the default Accent (green).
4. BEFORE `GET /app` answers, and while it is failing, THE PWA SHALL show the Neutral_Shell. A switch of business SHALL go through
   the Neutral_Shell again (it already reloads the setup). No colour of the wrong industry SHALL appear at any moment.
5. THE screen with no business (`NoBusiness`) SHALL use the default Accent.
6. THE PWA's code SHALL name no industry, so K9 (`apps/contentbu/backend/tests/test_agnostic_app.py`) keeps passing unchanged.
7. A property test SHALL check that every industry in `apps/contentbu/industries/` gets a valid Accent, that each Industry_Theme's
   declared Accent is the one returned, and that any other string (generated) gets the default.
8. *Assumption (Question 1):* the Industry_Themes are two new files in `apps/contentbu/industries/<industry>/`. Until the owner
   answers, this requirement is built last among the Part A requirements and the Checkpoint shows the orange Accent only by forcing
   the attribute in a screenshot.

### Requirement 3: Cards, buttons and type (Part A)

**User Story:** As the owner, I want every screen to have the same calm structure and one obvious next step, so that I never wonder
which button to press.

#### Acceptance Criteria

1. EVERY `button` and `a.button` SHALL be a Secondary_Button (transparent, `--edge` border, `--text` label) unless it has the class
   `primary`, which makes it a Primary_Button (`--accent` fill, `--on-accent` label). A forgotten class gives a secondary button,
   never a second primary.
2. EACH screen state SHALL have at most one Primary_Button: the main action of that state. On the Idea Board each idea Card counts
   as its own context and may have one (its "Generate post" button; Question 4). The primary action of every screen state is listed in
   `design.md` ("One primary per state").
3. A test SHALL render each screen in its main states and count Primary_Buttons (at most one per state; at most one per idea Card).
4. Cards SHALL use `--surface`, a 1 px `--line` border, a 0.75 rem radius and at least 1 rem of padding (1.25 rem from 600 px wide).
5. EVERY interactive element SHALL keep a target of at least 44 x 44 CSS px and a visible focus ring (2 px `--accent`, 2 px offset;
   bone in the Neutral_Shell).
6. Text SHALL use the system font stack. Headings SHALL use one display weight (700) and may prefer a rounded system face where the
   device has one (`ui-rounded`). THE PWA and the Startup_Site SHALL make no request to a third-party host for fonts, icons or styles.

### Requirement 4: Empty, loading and error states with the theme (Part A)

**User Story:** As the owner, I want waiting and empty screens to look finished and calm, so that the app feels reliable even before
there is anything in it.

#### Acceptance Criteria

1. EVERY empty, loading and error state SHALL keep its current text (Question 5).
2. THE loading state (`Loading`) SHALL show a small Spine that pulses calmly (opacity, about 1.6 s per cycle, no movement) next to its
   text, with `role="status"` as today.
3. WHEN the device prefers reduced motion (`prefers-reduced-motion: reduce`), THE Spine SHALL not animate, and no transition in the
   PWA SHALL move or scale anything.
4. THE empty state (`Empty`) SHALL show a still Spine beside its text. The Idea Board's empty state is the example in the brief.
5. THE error state (`ErrorState`) SHALL keep `role="alert"`, its text and its retry button, drawn as a Card with a `--danger` left
   edge. It SHALL NOT use the Broken_Bone, which means only "a claim with no source" (Requirement 5).
6. Motifs SHALL be decorative (`aria-hidden="true"`): the state's text already says everything, so screen readers hear no extra words.

### Requirement 5: Bones are sources in the post view (Part A)

**User Story:** As the owner, I want to see at a glance which claims stand on a source and which do not, so that I trust the post
before I approve it.

#### Acceptance Criteria

1. IN "Claims and sources", EACH claim whose source is usable SHALL show a Bone_Mark at the start of its source line. WHERE the source
   has a safe link, the Bone_Mark SHALL be inside that existing link (one link, the same target as today); where the source is a capture
   reference with no link, the Bone_Mark is not a link.
2. A claim whose source capture has no source (`source.verified === false`, the case the number check refuses) SHALL show a
   Broken_Bone with the existing note ("From a capture with no source…") and the existing "add a source" field.
3. EACH dropped claim (the existing "Dropped claims" list shown after generation) SHALL show a Broken_Bone with its existing reason.
4. WHICH mark a claim gets SHALL be one pure function (`boneOf(claim)`), tested over every combination of `source` (absent, null,
   `verified` true, false, absent) and link (safe, unsafe, absent).
5. No new data, request or message SHALL be added: only how the existing claims, sources and check results are drawn. Bone_Marks and
   Broken_Bones are decorative (`aria-hidden="true"`) because the text beside them already says whether there is a source.
6. THE Broken_Bone SHALL meet UI_Contrast in `--danger` on the Card (7.64:1) and the Bone_Mark in `--muted` (7.58:1).

### Requirement 6: "Bury" replaces "Reject" (Part A)

**User Story:** As the owner, I want to bury an idea I do not want, in words that match the theme, so that discarding feels light.

#### Acceptance Criteria

1. THE Idea Board button that discards an idea SHALL read **"Bury"** in English and **"Enterrar"** in Spanish.
2. THE string key SHALL be renamed from `ideas.reject` to `ideas.bury` in both tables. The client call `rejectIdea`, the route
   `POST .../ideas/{id}/reject` and the stored status `rejected` SHALL stay as they are.
3. A tap on "Bury" SHALL ask inside the card, "Bury this idea?" ("¿Enterrar esta idea?"), with "Bury" ("Enterrar") and "Keep"
   ("Conservar"). Only the second "Bury" calls `rejectIdea`; "Keep" closes the question and changes nothing. Keep is the safe
   default: it receives the focus when the question opens, and Escape also keeps. No API change (Question 2, answered).
4. No owner-facing string in either table SHALL contain "Reject" or "Rechazar" afterwards (a test scans the tables).
5. `docs/es-review.md` SHALL be regenerated with `node scripts/i18n-review.mjs` (from `apps/contentbu/web`), not edited by hand.
6. THE EN/ES strings hook and the parity tests in `i18n.test.tsx` SHALL pass.

### Requirement 7: The bone "B" logo and the icons (Part A)

**User Story:** As the owner, I want a logo that people remember on my home screen, so that ContentBu is easy to find and looks like
a product.

#### Acceptance Criteria

1. THE Logo SHALL be one hand-made SVG master, `apps/contentbu/web/public/icons/logo.svg` (transparent background), with no text,
   no embedded image and no external reference. It follows the brief's sketch, made cleaner: even knobs, bowls that meet the spine at
   clear joints, strokes thick enough to read at 32 px.
2. `public/icons/icon.svg` (the favicon) SHALL be the Logo on a `--bg` rounded square. `icon-192.png`, `icon-512.png` and a new
   `icon-maskable-512.png` (the Logo inside the central 80 % safe zone on a full `--bg` square) SHALL be generated from the SVG by a dev
   script, with no new dependency (design.md, "Answers to the brief's questions", 3).
3. THE manifest SHALL list the 192 and 512 icons as `any` and the new maskable file as `maskable` (today the same 512 file is both),
   and `theme_color` and `background_color` SHALL be `--bg` (`#121016`). `index.html`'s `theme-color` meta SHALL match.
4. THE app header SHALL show the Logo before the word "ContentBu". The Logo is decorative there (`alt=""`): the heading says the name.
5. THE Logo SHALL read at 32 px (favicon) and at 512 px: checked on rendered images at 16, 32, 192 and 512 px, kept in
   `.local/screenshots-skeleton-theme/`.
6. A test SHALL check that every icon file the manifest and `index.html` name exists, that each PNG has the stated size, that the
   maskable file is separate, that the colours match the `--bg` Token, and that the SVGs contain no `<text>`, `<image>` or external
   `href`.

### Requirement 8: Phone first, and a checkpoint on a real phone (Part A)

**User Story:** As the owner, I want to see the new look on my phone before the whole app is changed, so that I can stop a wrong
direction early.

#### Acceptance Criteria

1. EVERY screen SHALL be checked at Phone_Size and at Desktop_Size, in English and in Spanish, with screenshots in
   `.local/screenshots-skeleton-theme/` (git-ignored).
2. THE work SHALL stop at the Checkpoint after the Tokens (Requirement 1), the Logo and icons (Requirement 7) and one screen, the
   Idea Board with "Bury" and its states (Requirements 3, 4, 6), and SHALL continue only when the owner says so.
3. FOR the Checkpoint, a Vite dev server SHALL run on port **5192**, on localhost only (no `--host`), with fake API data, for
   phone-size screenshots (390 x 844). This work stops it; no one else's process is touched. Ports 8001, 5174, 5175 and 5191 are not
   touched (Question 12, answered).
4. No horizontal scrolling SHALL appear at 320 px wide on any screen.

### Requirement 9: The AgentBu startup site (Part B)

**User Story:** As a judge or a small-business owner, I want a short, honest page that explains what AgentBu is and links to the app,
so that I understand the product in a minute.

#### Acceptance Criteria

1. `deploy/sites/agentbu/index.html` SHALL be one static page (HTML and CSS, no build step, no script needed to read it) with the same
   Tokens and Logo as the PWA, in this order:
   1. **Hero:** the Logo, "AgentBu", the line "A base for agents that know one small business, and never invent or leak anything."
      One primary link "See ContentBu" (`https://contentbu.web.app`) and one secondary "SupportBu, coming soon"
      (`https://supportbu.web.app`).
   2. **How it works:** a hand-made SVG of the skeleton. The spine is the business's memory (its profile and, soon, its money); each rib
      is an app. Three short rules the base gives every app, worded so each is true today (Question 6).
   3. **The two apps:** ContentBu (posts from the owner's own research, every claim with its source) and SupportBu (will talk to one
      customer with public information only and never give prices; coming soon).
   4. **Privacy:** one sentence on private capture in Chrome ("read on your computer; only the business part leaves"). No numbers.
   5. **Founder:** "Jose Hernandez, founder of ContaBu", with no link until the owner adds one: a clearly marked `TODO(owner)` comment
      holds the place of the LinkedIn link. No invented URL, photo, quote, customers or metrics.
2. A Spanish version of the same page SHALL be `deploy/sites/agentbu/es/index.html` (`lang="es"`), written in plain Spanish for the
   owner, with each page linking to the other ("Español" / "English") and declaring the other with `hreflang`.
3. THE drawing SHALL have a text alternative (`<title>` and the labels as real text), and every image SHALL have `alt`.
4. THE site SHALL load nothing from another host (only its own `logo.svg`, inline CSS and the SVG), and SHALL meet the same contrast
   and 44 px target rules as the PWA.
5. THE site SHALL keep passing `deploy/check_static.py` unchanged (it needs an `index.html` per site).

### Requirement 10: The SupportBu page (Part B)

**User Story:** As a visitor, I want SupportBu's page to look like part of the same product, so that I trust it is real.

#### Acceptance Criteria

1. `deploy/sites/supportbu/index.html` SHALL use the Startup_Site's header (Logo, "AgentBu" linking to `https://agentbu.web.app`),
   footer and Tokens, with its existing "coming soon" text in English and Spanish.
2. THE Logo file of both sites SHALL be byte-identical to `apps/contentbu/web/public/icons/logo.svg` (a test checks it).

### Requirement 11: Boundaries and checks

**User Story:** As the owner's architect, I want the theme to change only what it says, so that Team A's work and the product's
guards are untouched.

#### Acceptance Criteria

1. THE work SHALL change only `apps/contentbu/web/`, `deploy/sites/` and `docs/` (`es-review.md` regenerated, a `kiro-log.md` entry at
   the end), plus the spec itself. The Industry_Themes need the owner's answer to Question 1 first.
2. No new dependency SHALL be added to any `package.json`.
3. THE existing web tests (224) SHALL keep passing, with `npm.cmd test` and `npm.cmd run typecheck` clean. New tests cover the
   contrast table, the Accent, the primary count, the bones, "Bury" and the logo files.
4. K9 for the app (`test_agnostic_app.py`) SHALL pass unchanged, run from `apps/contentbu/backend/.venv/Scripts/python`.
5. `.env` SHALL never be read. No cloud command SHALL be run.

## Questions

**Answered by the owner when the spec was approved** (see the end of `tasks.md`): Question 1 option (a), built in task 5;
Question 2, the guard is added (Requirement 6.3); Question 5, the text stays; Question 12, phone-size screenshots only with fake data;
every other assumption accepted; Questions 8 and 9 belong to Team A.

Points where this spec disagrees with the brief, or where the code makes something harder than the brief assumes. The requirements
above follow the brief; the assumption each question uses is stated.

1. **The brief's `data-industry` selector would fail K9.** The brief has CSS choose the accent from a `data-industry` attribute. The
   second K9 scan (`test_agnostic_app.py`) reads every `.css`, `.ts`, `.tsx`, `.html` and `.md` file under `apps/contentbu/web/`
   (tests excepted) and fails on a quoted `"construction"`, so `[data-industry="construction"]` or a slug table in the PWA would break
   the build. Writing the slug unquoted would pass the regular expression but break the rule the guard exists for. Three ways out:
   **(a)** each ContentBu industry folder declares its accent in a small `theme.json` (`{"accent": "orange"}`), which the PWA reads at
   build time with `import.meta.glob`. The PWA names no industry, and a new industry (the restaurant in the demo) picks an accent
   without code; **(b)** add the accent to the pack and to `GET /app`, which changes `AppSetupOut` in the base (Team A); **(c)** let
   the K9 scan allow a list of slugs in one PWA file (a change to a test in `apps/contentbu/backend/`). All three touch a folder
   outside this spec's three. *Assumption:* (a), with `theme.json` in `apps/contentbu/industries/construction/` (orange) and
   `.../professional-services/` (green), and the `new-industry` steering later naming the file as optional. Requirement 2 is built
   after the Checkpoint so the answer can arrive first. The attribute is `data-accent` (its value is a colour name, never a slug).
2. **"Bury" has no confirmation today.** The brief says "with the existing confirmation behaviour", but the Idea Board calls
   `rejectIdea` on the first tap, with nothing to confirm or undo. Adding a confirmation or an undo is new behaviour. *Assumption:* one
   tap, as today. If the owner wants a guard, the smallest is an inline "Bury this idea? Bury / Keep" in the card (two strings, no API
   change), done after the Checkpoint.
3. **No claim on screen is "refused for having no source".** The post's `claims` always point to a capture. A claim with no usable
   source appears in two places only: a claim whose capture has no source (`source.verified === false`, which the number check
   refuses until the owner adds one) and the "Dropped claims" list (removed at generation, shown only right after generating, from the
   navigation state; it is gone after a reload). *Assumption:* the Broken_Bone goes on both, with their existing messages
   (Requirement 5). Nothing new is stored to keep dropped claims after a reload.
4. **"One primary button per screen" and the Idea Board.** The board shows one card per idea, each with its own "Generate post". With
   one primary for the whole screen, either one card is arbitrarily highlighted or none is. Today almost every button is filled
   (the Post View's publish panel has three filled actions side by side). *Assumption:* one primary per state, and one per idea card
   on the board; every other button becomes secondary.
5. **The brief's empty-board text changes the text and the metaphor.** The brief says states "keep their text", then suggests "No
   ideas yet. Send a capture to grow the first rib." In the brief's own metaphor a rib is an app, not an idea, and the new sentence
   would also change a tested Spanish string. *Assumption:* the text stays ("No ideas yet. Submit a capture to get started.") and the
   bare Spine says "nothing here yet" visually. If the owner prefers new words, they are a two-string change.
6. **One of the three rules on the site is not true today.** "Private facts are used to decide, never said in public" describes the
   business-data spec, which is a draft (0 of 63 tasks done) with no code in the base. The brief also forbids claims that are not true
   today. *Assumption:* the three rules read "Nothing is invented: every claim links to its source." / "What is personal stays out:
   personal captures are dropped, and private capture reads on your computer." / "A person approves: nothing is published for you."
   The section heading is "Privacy" rather than "Privacy, measured", since there are no measurements to show yet.
7. **The thin border fails 3:1 for controls.** `#3A3445` is 1.58:1 on the background and 1.46:1 on a card. That is fine for a
   card outline, which identifies nothing, but an input or an outlined button needs 3:1. *Assumption:* keep `#3A3445` as `--line` for
   cards and add `--edge` `#776F82` (3.94:1 and 3.65:1) for controls. Every other value in the brief passes AA as given.
8. **The private-capture page at `/private-capture/` (Team A).** Its own `page/styles.css` repeats the purple palette (`--bg #1f1b2e`,
   `--accent #9b8cff`, `.problem #ffb4a8`) and fills every button. The PWA's own private-capture *screen*
   (`web/src/screens/PrivateCapture.tsx`) is in this spec and gets the theme. *Question for Team A:* replace that file's `:root`
   values with the new Tokens (same names, plus `--line` and `--edge`), make "Start over", "Copy note" and the second choice of each
   pair `secondary`, and use `--danger` for `.problem`. Until then the standalone page stays purple next to a bone-and-green PWA.
9. **Hosting headers for the new files (Team A).** `firebase.json` sends `Cache-Control: no-cache` only for `/index.html` on the
   agentbu site, so `/es/index.html` and `logo.svg` get Hosting's default caching, and a change may take up to an hour to show.
   Icons under `/icons/` on the contentbu site have no header either. *Question for Team A:* add `no-cache` for `/es/index.html`, or
   accept the default. This spec does not change `firebase.json`.
10. **The owner's iPhone keeps the old home-screen icon.** iOS takes the `apple-touch-icon` when the app is added to the home
    screen. Andrés will see the new icon only after removing ContentBu from the home screen and adding it again. Android updates
    installed icons from the manifest on its own schedule. *Assumption:* the write-up says so; nothing in the code can force it.
11. **Orange next to amber.** In a construction business the orange Accent sits next to amber warnings (unverified sources, advisory
    notes), and the two hues are close. *Assumption:* warnings keep their words and their icon, so colour is never the only signal.
    The owner judges the pair on a phone at the Checkpoint (the orange screenshot is forced, Question 1).
12. **How the owner sees the Checkpoint on a phone.** A phone reaches the dev server only if Vite listens on the local network
    (`--host`) and has a backend to proxy to. The owner's backend on 8001 holds real data, and plain `http://` on the network is not a
    secure context, so the clipboard and the service worker do not work there. *Assumption:* at the Checkpoint this work asks the
    owner whether to run Vite on 5192 with `--host` and `VITE_PROXY_TARGET=http://localhost:8001` (read-only looking, the owner's
    choice), or to send phone-size screenshots only.
