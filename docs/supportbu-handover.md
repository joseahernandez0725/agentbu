# SupportBu: handover note for Team A

Everything SupportBu needs to go live, in the order of a release. Nothing under `deploy/`, `firebase.json` or `.firebaserc` was
edited by this work, and no cloud command was run; every change below is yours to make and review. Spec: `.kiro/specs/supportbu/`.
Build log: `docs/kiro-log.md`, section "supportbu".

## 1. What ships

| Part | Where | Notes |
|---|---|---|
| Backend app | `apps/supportbu/backend` (package `supportbu`, entry point `agentbu.apps: supportbu`) | Registers on the same backend process as ContentBu. No table, **no migration** (its Alembic branch is empty). |
| Base additions (please review before `main`) | `agentbu/tools/untrusted.py` (+ `PUBLIC_MODULES`), `"conversation": False` in `config.py`, optional `max_tokens` in `NebiusClient.complete` and `FakeNebiusClient`, `agentbu/web-kit/` (`tokens.css`, `logo.svg`, README) | Additive. ContentBu's behaviour does not change (`max_tokens` defaults to `None`, so its requests are byte-identical). Base suite 399 passed. |
| Data | `agentbu/industries/construction/businesses/demo-home-repairs/profile.json` gained fictional `public_info` (services, hours, areas) | Re-seed Demo Home Repairs so production has it (section 3). Services and hours are written "English / Spanish"; the app shows one half per language (`supportbu.strings.in_language`: exactly one `" / "`, English first). The public info route takes `?language=en\|es` (default `en`). |
| The page | `apps/supportbu/web` (React + Vite, two entries: `/` for customers, `/owner/` for the owner) | Built to `apps/supportbu/web/dist`. Replaces the "coming soon" placeholder on the `supportbu` Hosting site. |
| Local check | `apps/supportbu/scripts/support_check.py` | A developer tool against a local `*_test` database; not part of the image. |

## 2. The image (`deploy/backend.Dockerfile`)

- **Install the SupportBu package** next to the base and ContentBu (the same way ContentBu is installed). Without it the entry point is
  not found and no SupportBu route exists. It depends only on `agentbu`; no new third-party dependency.
- With two apps installed, `create_default_app` combines their limits (`combine_limits`). Both build the base fields from the same
  environment, so they agree. SupportBu's own fields have defaults and no environment variable: 3 quote requests per address per hour,
  20 per business per hour, 8 customer turns per conversation.
- The smoke check can add `GET /api/supportbu/health` → `{"app": "supportbu", "ok": true}` (no database, no token).

## 3. Settings and secrets of the service

| Setting | Secret | Value for the release | Already exists? |
|---|---|---|---|
| `PUBLIC_BUSINESS_IDS` | no | **The production id of Demo Home Repairs only.** ContaBu and Master of the Fixes are not listed (owner's decision). Every business listed here is treated as a demo business: its requests are marked demo and deleted after 24 hours | yes (lean-base) |
| `PUBLIC_IP_HASH_KEY` | **yes** (Secret Manager) | a random 32-byte hex key. Empty: every public route answers 503 | yes (lean-base) |
| `PUBLIC_APP_CHECK` | no | `required` (the default). `off` is refused at start unless the database is local | yes |
| `FIREBASE_PROJECT_NUMBER` | no | the project number of `contentbu-73210` (the number, not the id). Empty: public routes closed | yes |
| `JUDGES_CODE_HASHES` | **yes** (Secret Manager) | SHA-256 (hex) of the judges' code. Only the hash; the code goes in the Devpost form | yes |
| `NEBIUS_PUBLIC_DAILY_COST_CAP_USD`, `NEBIUS_JUDGES_DAILY_COST_CAP_USD` | no | the defaults (0.25, 0.5) are far above what the local run used: 8 conversation turns cost $0.0007 | yes |
| `PUBLIC_PER_IP_PER_HOUR` | no | **30, the default, also for the judging window (owner's decision: no change).** A full conversation is about 10 calls, so one address gets about three conversations an hour (it is the base's setting, shared by every public route) | yes |
| `NEBIUS_REASONING_BY_PURPOSE` | no | nothing to do: `conversation` is now off by default in the base | — |

**Seeding Demo Home Repairs** (from your computer, as before; the image drops `businesses/` folders):
`python -m agentbu.seed --industry construction --business demo-home-repairs`. The seed updates the existing row (same industry and
name), adding `public_info`. Then put its id in `PUBLIC_BUSINESS_IDS`.

**The owner's token** for the owner view (the existing `pwa` label, no new label, no migration):
`python -m agentbu.token issue --business <demo home repairs id> --label pwa`. The owner pastes it on `/owner/?b=<id>`; it stays in that
browser tab only (`sessionStorage`, key `supportbu.token`). A `pwa` token also opens that business's ContentBu routes.

## 4. Hosting: the `supportbu` site (`firebase.json`)

The page must reach the API **on its own origin**: the base's CORS allows only `Authorization` and `Content-Type`, so the
`X-Firebase-AppCheck` and `X-Judges-Code` headers cannot cross origins. Add to the `supportbu` site, before any other rewrite:

```json
"rewrites": [
  { "source": "/api/**", "run": { "serviceId": "contentbu-api", "region": "us-west1" } },
  { "source": "/owner/**", "destination": "/owner/index.html" }
],
"headers": [
  { "source": "/index.html", "headers": [{ "key": "Cache-Control", "value": "no-cache" }] },
  { "source": "/owner/index.html", "headers": [{ "key": "Cache-Control", "value": "no-cache" }] },
  { "source": "/assets/**", "headers": [{ "key": "Cache-Control", "value": "public, max-age=31536000, immutable" }] }
]
```

(The same service as ContentBu: one backend process serves both apps. Public routes already answer `Cache-Control: no-store`.) No change
to `CORS_ALLOWED_ORIGINS` is needed with the rewrite, and none should be made: that list also applies to the owner routes.

## 5. The page's build (`deploy/build_static.sh`) and its check (`deploy/check_static.py`)

- **Build** `apps/supportbu/web` with `npm ci` and `npm run build`, and copy `apps/supportbu/web/dist/.` into
  `deploy/public/supportbu/` **instead of** `deploy/sites/supportbu/`. Keep `deploy/sites/supportbu/` in the repository: a ContentBu
  web test (`apps/contentbu/web/src/sites.test.ts`) reads it.
- **App Check in the build:** the customer page reads four public values at build time, as Vite environment variables:
  `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_APP_ID`, `VITE_FIREBASE_PROJECT_ID`, `VITE_RECAPTCHA_SITE_KEY`. They are public (they end up in
  the bundle) and can come from the same production Firebase web configuration private-capture uses, or from a **web app registered for
  SupportBu** in the same project (recommended: its own `appId`). Without them the page sends no App Check token and every public call
  answers 401. Never set `VITE_APPCHECK_DEBUG` in a production build (the code refuses the debug provider in a production build anyway).
- **reCAPTCHA Enterprise key:** add `supportbu.web.app` (and any custom domain) to the key's allowed domains, and enable App Check
  enforcement for the app you use.
- **`check_static.py`:** today it requires the production provider only for the ContentBu site. For `supportbu`, the useful checks are:
  no `firebase-config*.json`, no source map, no `.env` (already generic), plus the site key present in the bundle (search for the value of
  `VITE_RECAPTCHA_SITE_KEY`) and `owner/index.html` present. The owner bundle must not contain the Firebase SDK (a web test checks the
  sources; a static check on `dist/assets` would make it certain).

## 6. Retention and logs

- Quote requests are deleted by the app itself, whatever their status: **24 hours** after they arrive for a demo business (every business
  in `PUBLIC_BUSINESS_IDS`), or when the request itself is marked demo; **30 days** for a real business (the owner's decision on
  Question 10). The same purge (`supportbu/retention.py`) runs before a request is created and before the owner's list for any business,
  and once at each cold start for the demo businesses. No setting: both periods are constants in the code.
- **A service that scales to zero has no timer**: between the last request and the next start an expired request can stay, and a real
  business is purged only when a request arrives or its owner opens the list. A scheduled job calling a purge (a base tool, not built)
  would close the gap.
- **The purge looks at the newest 500 requests of a business** (the base's list is newest first, with no paging). That covers a demo
  business (20 an hour for 24 hours is 480). A real business with more than 500 requests in 30 days would keep its oldest ones until the
  list shrinks; no real business is public in this release, so none can receive requests yet.
- The app logs only fixed event names with the business id, the mode, counts and rule names (`supportbu.events`). In the local run under
  uvicorn those lines did not reach the script's own file handler; please check after the first deploy that `supportbu` events reach Cloud
  Logging (they go through the standard `logging` module, logger `supportbu`).
- Customer text is never logged; the base's access log prints method, redacted path, status and duration only.

## 7. Hooks (FYI, no action)

The three Kiro hooks' matchers now accept Windows paths (`\`), relative and Linux paths. File hooks fire only for files the agent
creates or saves, not for files made in the editor; the guides say so.
