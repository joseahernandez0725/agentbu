#!/usr/bin/env bash
# Assemble the three Hosting folders under deploy/public/ (git-ignored):
#   contentbu/   the PWA (apps/contentbu/web) and the private-capture page at /private-capture/
#   agentbu/     deploy/sites/agentbu (a small landing page)
#   supportbu/   deploy/sites/supportbu (a placeholder page)
# Then run deploy/check_static.py on the result. Nothing here talks to Google Cloud.
#
# Needs apps/contentbu/private-capture/firebase-config.production.json (the owner's file, git-ignored, public values only) with the
# production Firebase web config and appCheck.provider = "recaptcha-enterprise". Both Vite builds read it in place of
# firebase-config.local.json (which stays on the debug provider for localhost). The check at the end fails on the debug provider and
# when the production provider is missing from a bundle.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/deploy/public"

if [ ! -f "$ROOT/apps/contentbu/private-capture/firebase-config.production.json" ]; then
  echo "build_static: apps/contentbu/private-capture/firebase-config.production.json is missing" >&2
  exit 1
fi

rm -rf "$OUT"
mkdir -p "$OUT/contentbu/private-capture" "$OUT/agentbu" "$OUT/supportbu"

echo "== private-capture page"
(cd "$ROOT/apps/contentbu/private-capture" && npm run build)
cp -R "$ROOT/apps/contentbu/private-capture/dist/." "$OUT/contentbu/private-capture/"

echo "== PWA"
# A local apps/contentbu/web/.env would be baked into the bundle (the default business id of the development database).
# Variables in the environment win over .env files, so the empty values below keep production free of it: the device
# starts on the "add your business" screen.
(cd "$ROOT/apps/contentbu/web" && VITE_BUSINESS_ID="" VITE_API_BASE_URL="/api" npm run build)
cp -R "$ROOT/apps/contentbu/web/dist/." "$OUT/contentbu/"

echo "== landing pages"
cp -R "$ROOT/deploy/sites/agentbu/." "$OUT/agentbu/"
cp -R "$ROOT/deploy/sites/supportbu/." "$OUT/supportbu/"

echo "== checks"
"$ROOT/apps/contentbu/backend/.venv/bin/python" "$ROOT/deploy/check_static.py" "$OUT"
