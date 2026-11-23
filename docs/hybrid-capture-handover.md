# Hybrid capture: handover to Team A (task 8.3)

What the private-capture page needs to go live with App Check on the hosted site, in the order of a release. Kiro ran no cloud command
and edited nothing under `deploy/`, the root `firebase.json` or `.firebaserc`. The steps that touch the console or the cloud are yours.

## What changed in the code (tasks 8.1 and 8.2)

- **A cloud summary waits for the first App Check token** (`src/firebase/appCheckGuard.ts`, `requireFirstToken`, 15 s). With no token
  (an error result from the SDK, an empty token, a throw or the timeout) the cloud AI service is not created, no request reaches the
  Gemini endpoint, and the owner reads "This page could not confirm it is the real ContentBu page, so nothing was sent to the cloud."
  The next click retries. The on-device path is unchanged: it still loads no App Check.
- **The production build bundles only the public fields** of `firebase-config.production.json` (the six Firebase web values,
  `appCheck.provider`, `appCheck.siteKey`, `backendUrl`) and **stops** if `appCheck.provider` is not `recaptcha-enterprise`
  (`build/publicConfig.ts`). Before, the whole JSON object was bundled, so any extra field in the file would have been served.
  `deploy/build_static.sh` needs no change; it now fails earlier, at `npm run build`, for the case `check_static.py` already caught.
- **The module's own `firebase.json` and `.firebaserc`** are for a copy of the folder on a site of its own (`npm run build:standalone`).
  They do not replace the root `firebase.json`.

The provider stays **reCAPTCHA Enterprise** (Fraud Defense), as decided in the deployment spec (Question 11). The hybrid-capture spec's
task text says "reCAPTCHA v3"; that text is older than the decision.

## Steps

1. **Fraud Defense key.** In the Google Cloud console for `contentbu-73210`, the score-based website key must list `contentbu.web.app`
   (and `contentbu-73210.web.app` if that host is used). If the deployment's key already does, nothing to do.
2. **App Check.** Firebase console, **App Check > Apps**, the web app: reCAPTCHA Enterprise with that site key, and **AI Logic**
   enforcement on. (Since 2 Nov 2026 AI Logic requires App Check.)
3. **Production config.** `apps/contentbu/private-capture/firebase-config.production.json` (git-ignored): the production web config,
   `"appCheck": {"provider": "recaptcha-enterprise", "siteKey": "<site key>"}` and `"backendUrl": "https://contentbu.web.app"`.
   Extra fields are now dropped from the build, but keep the file to these.
4. **Build and check.** `deploy/build_static.sh` (builds the page into `deploy/public/contentbu/private-capture/` and runs
   `check_static.py`).
5. **Deploy.** `firebase deploy --only hosting:contentbu` from the repository root (or your Release, `deploy/release.sh`).
6. **CORS.** Not needed for `contentbu.web.app/private-capture/`: the page and `/api/**` share the origin. Only a page on another
   origin (a standalone copy) needs that origin in the backend's `CORS_ALLOWED_ORIGINS`.
7. **Token.** Issue an `extension` token for the demo business
   (`python -m agentbu.token issue --business <id> --label extension`; the command lives in the base, there is no `contentbu.token`) and paste it in the page's Settings. Not in a committed file.
8. **Report the URL** (expected `https://contentbu.web.app/private-capture/`) so Kiro can run task 10.5 (basic mode on the public
   URL in headless Chrome, no local port).

## Proposed: security headers on the root `firebase.json` (yours to decide)

The root `firebase.json` sends only cache headers for `/private-capture/**`. The module's own `firebase.json` sends a CSP and
security headers; the equivalent block for the `contentbu` site, path `/private-capture/**`, is below. The backend is the same origin
there, so `connect-src` needs `'self'` and not the backend's address. It is not applied, because the root file is yours and the CSP
should be tried in a preview channel first (the PWA at `/` is not covered by it).

```json
{
  "source": "/private-capture/**",
  "headers": [
    { "key": "Content-Security-Policy", "value": "default-src 'self'; script-src 'self' https://www.google.com/recaptcha/ https://www.gstatic.com/recaptcha/; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self' https://firebasevertexai.googleapis.com https://content-firebaseappcheck.googleapis.com https://firebaseremoteconfig.googleapis.com https://firebaseinstallations.googleapis.com https://www.google.com/recaptcha/; frame-src https://www.google.com/recaptcha/ https://recaptcha.google.com/recaptcha/; worker-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'" },
    { "key": "Referrer-Policy", "value": "no-referrer" },
    { "key": "X-Content-Type-Options", "value": "nosniff" }
  ]
}
```

The reCAPTCHA hosts are the ones Google lists for a CSP ([Fraud Defense FAQ](https://docs.cloud.google.com/recaptcha/docs/faq)).
The Google API hosts are read from the installed SDK (firebase 13.3.0), and `tests/hosting.test.ts` fails if the SDK starts using
one the CSP does not allow. `style-src 'unsafe-inline'` is there because the reCAPTCHA script may style its badge inline; it was not tried without it on a real host. The current root rule
gives `/private-capture/index.html` `no-cache`; the module asks for `no-store` (the page holds no data, so either is safe).

## What Kiro needs back

- The public URL, once deployed (task 10.5 is pending until then).
- Whether a cloud summary on the hosted page works (manual checklist, section 7), which proves the App Check token path for real.
