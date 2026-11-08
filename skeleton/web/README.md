# ContentBu web (skeleton/web)

React + Vite + TypeScript installable PWA, mobile-first. Three screens: Submit Capture, Idea Board, Post View.
Copy `.env.example` to `.env` and set `VITE_BUSINESS_ID` to the seeded business id.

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
