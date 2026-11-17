#!/usr/bin/env bash
# Assemble the three Hosting folders under deploy/public/ (git-ignored):
#   contentbu/   the PWA (apps/contentbu/web) and the private-capture page at /private-capture/
#   agentbu/     deploy/sites/agentbu (a small landing page)
#   supportbu/   deploy/sites/supportbu (a placeholder page)
# Then run deploy/check_static.py on the result. Nothing here talks to Google Cloud.
#
# Needs apps/contentbu/private-capture/firebase-config.local.json with the production Firebase web config and
# appCheck.provider = "recaptcha-v3" (the owner's file, git-ignored). With the debug provider the check below fails.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/deploy/public"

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
python3 "$ROOT/deploy/check_static.py" "$OUT"
