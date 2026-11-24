#!/usr/bin/env bash
# Assemble the three Hosting folders under deploy/public/ (git-ignored):
#   contentbu/   the PWA (apps/contentbu/web) and the private-capture pages at /private-capture/ (the capture page, index.html, and the
#                transactions page, transactions.html: two entries of one build, one filtered production configuration)
#   agentbu/     deploy/sites/agentbu (a small landing page)
#   supportbu/   the SupportBu page (apps/supportbu/web): the customer page at / and the owner's at /owner/
# Then run deploy/check_static.py on the result. Nothing here talks to Google Cloud.
#
# Needs apps/contentbu/private-capture/firebase-config.production.json (the owner's file, git-ignored, public values only) with the
# production Firebase web config and appCheck.provider = "recaptcha-enterprise". Both Vite builds read it in place of
# firebase-config.local.json (which stays on the debug provider for localhost). The check at the end fails on the debug provider and
# when the production provider is missing from a bundle.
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

echo "== SupportBu page"
(cd "$ROOT/apps/supportbu/web" && npm run build)
cp -R "$ROOT/apps/supportbu/web/dist/." "$OUT/supportbu/"
echo "== landing page"
cp -R "$ROOT/deploy/sites/agentbu/." "$OUT/agentbu/"

echo "== checks"
"$ROOT/apps/contentbu/backend/.venv/bin/python" "$ROOT/deploy/check_static.py" "$OUT"
