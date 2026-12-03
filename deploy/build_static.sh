#!/usr/bin/env bash
# Assemble the four Hosting folders under deploy/public/ (git-ignored):
#   contentbu/   the PWA (apps/contentbu/web). The old standalone pages at /private-capture/ are no longer built or copied: firebase.json
#                redirects /private-capture and /private-capture/** (301) to https://filterbu.web.app, where the module is served now.
#                The PWA still bundles the private-capture module from source (its capture screen), so the file below is still needed.
#   agentbu/     deploy/sites/agentbu (a small landing page)
#   supportbu/   the SupportBu page (apps/supportbu/web): the customer page at / and the owner's at /owner/
#   reviewbu/    the ReviewBu page (apps/reviewbu/web): the owner's page only, at /
# Then run deploy/check_static.py on the result. Nothing here talks to Google Cloud.
#
# Needs apps/contentbu/private-capture/firebase-config.production.json (the owner's file, git-ignored, public values only) with the
# production Firebase web config and appCheck.provider = "recaptcha-enterprise". The PWA's Vite build reads it in place of
# firebase-config.local.json (which stays on the debug provider for localhost). The check at the end fails on the debug provider and
# when the production provider is missing from the bundle.
#
# The SupportBu page needs apps/supportbu/web/firebase-config.production.json in the same way (copy firebase-config.production.example.json
# and fill in the public values; git-ignored). Its build bundles only the four public values and stops without the file or with a
# provider other than "recaptcha-enterprise". deploy/sites/supportbu stays in the repository (a web test reads it) but is no longer copied.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/deploy/public"

if [ ! -f "$ROOT/apps/contentbu/private-capture/firebase-config.production.json" ]; then
  echo "build_static: apps/contentbu/private-capture/firebase-config.production.json is missing" >&2
  exit 1
fi

if [ ! -f "$ROOT/apps/supportbu/web/firebase-config.production.json" ]; then
  echo "build_static: apps/supportbu/web/firebase-config.production.json is missing" >&2
  exit 1
fi
rm -rf "$OUT"
mkdir -p "$OUT/contentbu" "$OUT/agentbu" "$OUT/supportbu" "$OUT/reviewbu"

echo "== PWA"
# A local apps/contentbu/web/.env would be baked into the bundle (the default business id of the development database).
# Variables in the environment win over .env files, so the empty values below keep production free of it: the device
# starts on the "add your business" screen.
(cd "$ROOT/apps/contentbu/web" && VITE_BUSINESS_ID="" VITE_API_BASE_URL="/api" npm run build)
cp -R "$ROOT/apps/contentbu/web/dist/." "$OUT/contentbu/"

echo "== SupportBu page"
# The public demo business of the entry shown without ?b=: the first id of PUBLIC_BUSINESS_IDS in deploy/service.env.yaml (public, committed;
# the id is never written in the source). Not an id or no value: the build gets an empty value and the pages show their line without the button.
DEMO_ID="$(sed -n 's/^PUBLIC_BUSINESS_IDS:[[:space:]]*"\{0,1\}\([^",[:space:]]*\).*/\1/p' "$ROOT/deploy/service.env.yaml" | head -n 1)"
if ! printf '%s' "$DEMO_ID" | grep -Eq '^[0-9a-fA-F-]{36}$'; then
  echo "build_static: no demo business id in PUBLIC_BUSINESS_IDS; the SupportBu entry will have no demo button" >&2
  DEMO_ID=""
fi
(cd "$ROOT/apps/supportbu/web" && VITE_DEMO_BUSINESS_ID="$DEMO_ID" npm run build)
cp -R "$ROOT/apps/supportbu/web/dist/." "$OUT/supportbu/"
echo "== ReviewBu page"
# The owner's page only: one entry, no Firebase and no App Check, so it needs no production configuration file.
(cd "$ROOT/apps/reviewbu/web" && npm run build)
cp -R "$ROOT/apps/reviewbu/web/dist/." "$OUT/reviewbu/"
echo "== landing page"
cp -R "$ROOT/deploy/sites/agentbu/." "$OUT/agentbu/"

echo "== checks"
"$ROOT/apps/contentbu/backend/.venv/bin/python" "$ROOT/deploy/check_static.py" "$OUT"
