# ContentBu web (apps/contentbu/web)

React + Vite + TypeScript installable PWA, mobile-first. Three screens: Submit Capture, Idea Board, Post View.
Copy `.env.example` to `.env` and set `VITE_BUSINESS_ID` to the seeded business id. It is the **default business**: the one shown
when the device has chosen none, so a setup with one business keeps working.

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
meta tags in `index.html`. Icons in `public/icons/` are placeholders.

## Dependencies

All versions are pinned exactly. No secrets live here; the API is reached through the `/api` proxy.
