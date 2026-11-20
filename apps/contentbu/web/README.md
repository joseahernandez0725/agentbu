# ContentBu web (apps/contentbu/web)

React + Vite + TypeScript installable PWA, mobile-first. Three screens: Submit Capture, Idea Board, Post View.
Copy `.env.example` to `.env` and set `VITE_BUSINESS_ID` to the seeded business id. It is the **default business**: the one shown
when the device has chosen none, so a setup with one business keeps working.

The Submit Capture screen uses [private capture](../private-capture/README.md) (a `file:` dependency): personal text is filtered out
on the device before anything is sent. Without the module's Firebase configuration the screen shows the plain form and
"Private capture is off".

## Businesses on a device (publishing spec)
The device keeps a list of businesses, each with its own `pwa` token (in `localStorage`, key `contentbu.devices`). In **Settings** the owner
pastes a token; the app asks `GET /api/me` which business it belongs to and adds it. The header shows the current business's name; tapping it
lists the device's businesses and the public demos (`GET /api/demo-businesses`, set by `PUBLIC_DEMO_BUSINESS_IDS` on the backend) and switches.
A business with no token on the device is **view only**: reads are open, writes are refused by the server. A token saved by an older version
under `contentbu.pwa-token` is moved to the default business the first time the app starts. A token is never shown again and is only sent to
routes of its own business.

## Publishing an approved post (publishing spec)
An approved post that passed its checks shows **Copy caption**, **Share** (only where the browser shares files), **Open {network}** and
**Mark as posted** (with the optional public link, checked against the network's domains). ContentBu does not post for the owner. Where to open,
whether text can be prefilled and which domains a post link may use come from the style pack's network data (`GET /app`). Sharing and the
clipboard need an `https` page (or `localhost`).

## The skeleton theme (skeleton-theme spec)
Colours live only in `:root` of `src/styles.css` (tokens such as `--bg`, `--text`, `--edge`); `src/theme.test.ts` measures the WCAG contrast
of every pair the theme uses and fails under 4.5:1 for text or 3:1 for control edges. `--line` is for decorative card outlines only. Every
button is outlined unless it has `className="primary"`, the one main action of its state. The accent follows the business's industry: an
industry folder in `apps/contentbu/industries/<industry>/` may hold a `theme.json` (`{"accent": "orange"}`), read at build time by
`src/theme/accent.ts`; the app sets `data-accent` on `.app` once, and no screen names an industry. Before `GET /app` answers, the app shows a
neutral frame with no accent (`data-accent="none"`). Bones are sources: each claim in the Post View gets a bone beside its source, or a broken
bone when its capture has no source.

The logo is hand-drawn in `public/icons/logo.svg`. After editing it, run `node scripts/icons.mjs` to rebuild `icon.svg`, the PNG icons
(192, 512 and a separate maskable 512) and the copies in `deploy/sites/`; the script renders with Playwright's Chromium, or with the Edge or
Chrome already on the computer.

## A brand per demo business (lean-base spec, Requirement 13)
A demo business may have a logo and a brand: `agentbu/industries/<industry>/businesses/<business>/brand/logo.svg` (or `.png`) and the
`brand.json` that the new-brand hook writes next to it (`node .kiro/scripts/brand_from_logo.mjs <logo>`; it draws the logo in the
browser Playwright finds, takes the main colours and chooses an accent that reaches 4.5:1 on `--bg` and `--surface`, raising the
lightness when the logo's own colour fails, and saying so). Only the invented demo businesses listed in
`.kiro/scripts/demo_businesses.json` may have such a folder; a real business's logo stays in `apps/contentbu/backend/.local/`.

The PWA learns which brand a business has from a **build-time map**, not from the database: set `VITE_DEMO_BRANDS` when building or
serving, a JSON object from a demo business's id to its folder name, for example `VITE_DEMO_BRANDS='{"<business id>":"<business folder>"}'`.
A business that is not in the map has no brand; an unset or invalid variable means no brand at all. The accent is then, in order:
the business's brand (`src/theme/brand.ts`, applied as `--accent` on `.app`, `data-accent="brand"`), the industry's `theme.json`, the
default green. The brand changes `--accent` only; the meaning colours (green passed, amber warning, red failed) and `--on-accent` are not
touched. The logo image itself is not shown in the app: only its accent is used.

## Commands

```
npm install
npm run dev         # Vite dev server, proxies /api to localhost:8001
npm run build       # typecheck + production build (dist/)
npm run typecheck
npm test            # vitest (jsdom) + fast-check
npm run test:e2e    # Playwright (run `npx playwright install chromium` once)
```

## PWA

`public/manifest.json`, `public/sw.js` (registered in production builds by `src/registerSW.ts`), and iOS/Android
meta tags in `index.html`. Icons in `public/icons/` are built from the logo by `scripts/icons.mjs`.

## Dependencies

All versions are pinned exactly. No secrets live here; the API is reached through the `/api` proxy.
