# Brief: the skeleton design (spec name: skeleton-theme)

Written by the owner's architect (Team B) for Kiro. Kiro writes requirements.md, design.md and tasks.md from it, asks where it
disagrees, and stops for review before building. Nothing here is code. Design is 20% of the Kiroween score: the theme must come
from the product, not be a costume.

## The idea in one paragraph

AgentBu is a **skeleton**: the base that knows one small business. Each app is a **rib** attached to it (ContentBu today,
SupportBu next); a new app or industry adds a rib. The ghost theme of the first version ("Bu" = "Boo") becomes a **skeleton
theme**: the category is Skeleton Crew, and the skeleton is literally the architecture. Inside ContentBu, **bones are sources**:
every claim of a post stands on a bone that links to where it came from; a claim with no source is a **broken bone**.

## Decisions already made by the owner (17 Nov 2026)

1. **Tone: elegant.** Near-black background, bone-coloured text, thin card borders, one primary action per screen, calm motion.
   It has to read as a real product for small businesses (Best Startup), not a Halloween party.
2. **The logo is the cartoon bone "B"** (option 3 of the owner's review): the "B" of "Bu" drawn as a chunky dog-bone spine with
   two bent bones as the bowls, a thick dark outline and rounded knobs. The playful mark sits inside an otherwise sober UI.
   The two bowls are the two apps (ribs). Reference sketch: see "Logo sketch" below.
3. **"Bury" replaces "Reject"** for discarding an idea: English "Bury", Spanish "Enterrar". Only the owner-facing words change;
   the API, the stored status (`rejected`) and the routes stay as they are.
4. **An orange accent for construction businesses** (Master of the Fixes, Demo Home Repairs). Professional services (ContaBu) keep
   green and amber. The accent is chosen in the PWA from the industry that `GET /app` already returns; nothing in the base changes.

## What this spec builds

### A. The PWA theme (`apps/contentbu/web/`)
- **Design tokens** in `src/styles.css` (`:root` custom properties), replacing the current purple ghost palette. Starting values,
  to be checked for WCAG AA contrast (4.5:1 for text, 3:1 for large text and UI borders) and adjusted by Kiro if they fail:
  background `#121016`, surface `#1B1822`, thin border `#3A3445`, bone text `#EDE6D3`, muted bone `#B3AA95`,
  primary green `#7BC79A`, amber `#E8B04B`, danger `#FF8A7A`; construction accent orange `#F08A3C`.
- **Per-industry accent:** one `data-industry` attribute on the app root, set from `GET /app`; the accent token changes with it.
  Unknown industries use the default (green). A test proves every industry in the app gets a valid accent and the default works.
- **Cards** with a 1 px border and generous padding; **one primary button** per screen (filled), everything else secondary
  (outlined). Same structure on every screen.
- **Typography:** a system font stack is fine; one display weight for headings. No web font unless it is free, small and
  self-hosted (no third-party font requests from the PWA).
- **States with the theme:** empty, loading and error states for every screen keep their text and gain a small skeleton motif
  (for example an empty idea board shows the logo's spine with no ribs: "No ideas yet. Send a capture to grow the first rib.").
  Loading uses a calm pulse; motion respects `prefers-reduced-motion`.
- **Bones are sources** in the post view: each claim in "Claims and sources" gets a small bone icon that links to its source.
  A claim the rule checks refused for having no source shows a broken bone with the existing message. No new data: only how
  the existing claims and check results are drawn.
- **"Bury"** on the idea board (EN "Bury", ES "Enterrar"), with the existing confirmation behaviour. Update `docs/es-review.md`
  with its script.
- **Logo and icons:** the cartoon bone B as an SVG (`public/icons/icon.svg`), the PNG icons (192, 512, maskable) generated from
  it, the manifest's `theme_color` and `background_color`, and the logo in the app header. The logo must read at 32 px
  (favicon) and at 512 px.
- Phone first: everything checked at 390 x 844 and 1280 x 800.

### B. The startup site (`deploy/sites/agentbu/index.html`, and the matching `deploy/sites/supportbu/index.html`)
`agentbu.web.app` is the website that the Best Startup prize asks for. Today it is a three-line page. It becomes a one-page
site, static HTML and CSS, same tokens and logo as the PWA:
1. **Hero:** the logo, "AgentBu", one line: "A base for agents that know one small business, and never invent or leak
   anything." Primary link: "See ContentBu" (https://contentbu.web.app). Secondary: "SupportBu, coming soon".
2. **How it works:** the skeleton drawing. The spine is the business's memory (profile and, soon, its money); each rib is an
   app. Three short rules the base gives every app: nothing is invented; private facts are used to decide, never said in
   public; a person approves.
3. **The two apps:** ContentBu (posts from the owner's own research, every claim with its source) and SupportBu (talks to one
   customer with public information only, never gives prices; coming soon).
4. **Privacy, measured:** one sentence on the private capture in Chrome ("read on your computer; only the business part
   leaves"). No numbers until the evaluation report exists.
5. **Founder:** Jose Hernandez, founder of ContaBu. A LinkedIn link: **leave a clearly marked placeholder**; the owner fills in
   the URL. Do not invent a URL, a photo, a quote, customers or metrics.
6. **Language:** English first, a Spanish version of the same page (a toggle or `/es/`), plain Spanish written for the owner.
`supportbu.web.app` gets the same header, logo and footer, with its "coming soon" text.

## Out of scope
- The base (`agentbu/backend/`), the private-capture module (`apps/contentbu/private-capture/`) and anything in business-data:
  Team A works there. If the theme needs a change in those folders (for example the private-capture page's colours), list it as
  a question; do not change it.
- Deployment. `deploy/build_static.sh`, `deploy/check_static.py` and `firebase.json` stay as they are unless a question is
  answered; production is released from Team A.
- New features, routes or data. Marketing claims that are not true today.
- AI-generated images. The logo and drawings are hand-made SVG.

## Constraints
- Kiro writes the code. The owner's architect wrote this brief and reviews.
- Branch `diseno` in `contentbu`. Touch only `apps/contentbu/web/`, `deploy/sites/` and `docs/` (this brief, `es-review.md`,
  `kiro-log.md` entry at the end).
- Every owner-facing string in English and Spanish; the EN/ES strings hook and the parity tests must pass.
- Existing tests keep passing (web 224 today). New tests for the accent choice, the "Bury" strings and the logo files existing.
- Accessibility: contrast checked with numbers in the design, focus rings visible, 44 px targets, icons with text alternatives.
- Ports: 8001, 5174, 5175 and 5191 are the owner's. Use 5192 for Vite and stop only what you started. Playwright screenshots in
  `.local/screenshots-skeleton-theme/` (git-ignored).
- Never read `.env`. No cloud commands. This computer is Windows: Python venvs use `.venv/Scripts/`, use `npm.cmd`/`npx.cmd` in
  PowerShell.
- Time: Mon 23 and Tue 24 Nov in the calendar; the spec should fit in about 8 hours of work, with a checkpoint after the tokens,
  logo and one screen (the owner looks at it on a phone) before the rest.

## Logo sketch (reference only, not final art)

```svg
<svg viewBox="0 0 190 240" xmlns="http://www.w3.org/2000/svg">
  <g stroke="#3A3226" stroke-width="6" fill="#3A3226" stroke-linecap="round">
    <circle cx="38" cy="30" r="10"/><circle cx="54" cy="30" r="10"/><circle cx="38" cy="212" r="10"/><circle cx="54" cy="212" r="10"/>
    <rect x="34" y="30" width="24" height="182" rx="8"/>
    <path d="M58 52 C150 40 160 120 58 116" fill="none" stroke-width="24"/>
    <path d="M58 134 C176 122 182 214 58 200" fill="none" stroke-width="24"/>
  </g>
  <g fill="#F1E8D2" stroke-linecap="round">
    <circle cx="38" cy="30" r="10"/><circle cx="54" cy="30" r="10"/><circle cx="38" cy="212" r="10"/><circle cx="54" cy="212" r="10"/>
    <rect x="34" y="30" width="24" height="182" rx="8"/>
    <path d="M58 52 C150 40 160 120 58 116" fill="none" stroke="#F1E8D2" stroke-width="17"/>
    <path d="M58 134 C176 122 182 214 58 200" fill="none" stroke="#F1E8D2" stroke-width="17"/>
  </g>
</svg>
```
Make it cleaner: even knobs, the bowls meeting the spine at clear joints, a version that still reads at 32 px.

## Questions Kiro should answer in the spec
1. Does every screen get its accent from one place, and what happens before `GET /app` answers (no flash of the wrong colour)?
2. Which existing styles of the private-capture page (inside the PWA) would look out of place, and what would the change be?
   (A question only: that module is Team A's.)
3. Can the PNG icons be generated from the SVG without a new runtime dependency (a dev script is fine)?
