#!/usr/bin/env bash
# One release of ContentBu, in steps that can each be run alone:
#
#   deploy/release.sh preflight   checks before anything is built
#   deploy/release.sh build       Cloud Build -> image in Artifact Registry
#   deploy/release.sh migrate     Cloud Run job: alembic upgrade head on the production database (stops on failure)
#   deploy/release.sh deploy      new service revision, NO traffic, tagged "candidate"
#   deploy/release.sh verify      health check on the candidate's own URL
#   deploy/release.sh promote     send 100% of traffic to the new revision
#   deploy/release.sh hosting     build the static sites, check them, firebase deploy
#   deploy/release.sh smoke       deploy/smoke_check.py against the public address
#   deploy/release.sh candidate   preflight + build + migrate + deploy + verify   (task 9.1: stops before promote)
#   deploy/release.sh all         candidate + promote + hosting + smoke
#
# Every gcloud and firebase command below carries --project explicitly. The owner's default project is another product's
# production, so nothing here reads it, and nothing changes it. No secret value is read, printed or written: the service
# receives two Secret Manager secrets by reference, pinned to a version number.
#
# Environment (all optional): TAG (default: git short sha, "-dirty" when the tree has changes), NEBIUS_SECRET_VERSION,
# DATABASE_SECRET_VERSION, PUBLIC_IP_SECRET_VERSION and JUDGES_SECRET_VERSION (default 1), SKIP_TESTS=1, ALLOW_NO_DEMO=1 (the smoke check accepts an empty demo list before seeding).
set -euo pipefail

PROJECT="contentbu-73210"
REGION="us-west1"
SERVICE="contentbu-api"
JOB="contentbu-migrate"
RUNTIME_SA="contentbu-run@${PROJECT}.iam.gserviceaccount.com"
SITE_URL="https://contentbu.web.app"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/apps/contentbu/backend/.venv/bin/python"
ALEMBIC="$ROOT/agentbu/backend/.venv/bin/alembic"
NEBIUS_SECRET_VERSION="${NEBIUS_SECRET_VERSION:-1}"
DATABASE_SECRET_VERSION="${DATABASE_SECRET_VERSION:-1}"
PUBLIC_IP_SECRET_VERSION="${PUBLIC_IP_SECRET_VERSION:-1}"
JUDGES_SECRET_VERSION="${JUDGES_SECRET_VERSION:-1}"
STATE_DIR="$ROOT/.local/release"   # git-ignored: image tag and previous revision of the last run
mkdir -p "$STATE_DIR"

default_tag() {
  local sha dirty=""
  sha="$(git -C "$ROOT" rev-parse --short HEAD)"
  [ -n "$(git -C "$ROOT" status --porcelain)" ] && dirty="-dirty"
  echo "${sha}${dirty}"
}
TAG="${TAG:-$(default_tag)}"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT}/contentbu/api:${TAG}"

say() { printf '\n== %s\n' "$*"; }

on_error() {
  echo >&2
  echo "release: FAILED in step '${CURRENT_STEP:-?}'." >&2
  if [ -f "$STATE_DIR/previous-revision" ] && [ -s "$STATE_DIR/previous-revision" ]; then
    local previous
    previous="$(cat "$STATE_DIR/previous-revision")"
    echo "release: the service keeps serving $previous unless promote already ran. To route traffic back to it:" >&2
    echo "  gcloud run services update-traffic $SERVICE --to-revisions ${previous}=100 --region $REGION --project $PROJECT" >&2
  fi
  if [ -f "$STATE_DIR/migrate-execution" ]; then
    echo "release: the migration job's last execution: $(cat "$STATE_DIR/migrate-execution")" >&2
    echo "  gcloud run jobs executions logs read $(cat "$STATE_DIR/migrate-execution") --region $REGION --project $PROJECT   # (or: gcloud logging read)" >&2
  fi
}
trap on_error ERR

preflight() {
  CURRENT_STEP=preflight
  say "preflight"
  [ -x "$PY" ] || { echo "missing $PY" >&2; return 1; }
  # The account must be logged in; the project is always named explicitly below.
  gcloud auth list --filter=status:ACTIVE --format="value(account)" | grep -q . || { echo "gcloud: no active account" >&2; return 1; }
  gcloud projects describe "$PROJECT" --project "$PROJECT" --format="value(projectId)" | grep -qx "$PROJECT"
  # Secrets in the repository and no .env in what Cloud Build would upload (scan_secrets also refuses .env files).
  "$PY" "$ROOT/deploy/scan_secrets.py" "$ROOT"
  if [ "${ALLOW_NO_DEMO:-0}" = "1" ]; then
    "$PY" "$ROOT/deploy/check_config.py" --release --allow-no-demo
  else
    "$PY" "$ROOT/deploy/check_config.py" --release
  fi
  # The two secret versions the service will be pinned to must exist and be enabled (their values are never read).
  for pair in "contentbu-nebius-api-key:$NEBIUS_SECRET_VERSION" "contentbu-database-url:$DATABASE_SECRET_VERSION" \
              "contentbu-public-ip-hash-key:$PUBLIC_IP_SECRET_VERSION" "contentbu-judges-code-hashes:$JUDGES_SECRET_VERSION"; do
    gcloud secrets versions describe "${pair#*:}" --secret "${pair%%:*}" --project "$PROJECT" --format="value(state)" | grep -qx ENABLED \
      || { echo "secret ${pair%%:*} version ${pair#*:} is not enabled" >&2; return 1; }
  done
  if [ "${SKIP_TESTS:-0}" != "1" ]; then
    (cd "$ROOT/apps/contentbu/backend" && .venv/bin/python -m pytest -q -p no:cacheprovider)
  fi
  echo "migration head in this commit: $(cd "$ROOT/agentbu/backend" && "$ALEMBIC" heads | head -1)"
  echo "image tag: $TAG"
}

build() {
  CURRENT_STEP=build
  say "build $IMAGE"
  (cd "$ROOT" && gcloud builds submit --project "$PROJECT" --region "$REGION" --config deploy/cloudbuild.yaml --substitutions "_TAG=$TAG" .)
  echo "$TAG" > "$STATE_DIR/image-tag"
}

migrate() {
  CURRENT_STEP=migrate
  say "migrate (Cloud Run job $JOB, image tag $TAG)"
  gcloud run jobs deploy "$JOB" --project "$PROJECT" --region "$REGION" --image "$IMAGE" --service-account "$RUNTIME_SA" --set-secrets "DATABASE_URL=contentbu-database-url:${DATABASE_SECRET_VERSION}" --command alembic --args=-c,/srv/migrate/alembic.ini,upgrade,head --max-retries 0 --task-timeout 600 --cpu 1 --memory 512Mi
  # --wait returns non-zero when the job fails, and the ERR trap then prints the execution to read.
  local out
  out="$(gcloud run jobs execute "$JOB" --project "$PROJECT" --region "$REGION" --wait --format="value(metadata.name)" 2>&1)" || {
    echo "$out" | tail -5 >&2
    gcloud run jobs executions list --job "$JOB" --project "$PROJECT" --region "$REGION" --limit 1 --format="value(name)" > "$STATE_DIR/migrate-execution" || true
    return 1
  }
  echo "$out" | tail -1 | tee "$STATE_DIR/migrate-execution"
}

deploy() {
  CURRENT_STEP=deploy
  say "deploy a revision with no traffic (image tag $TAG)"
  gcloud run services describe "$SERVICE" --project "$PROJECT" --region "$REGION" --format="value(status.traffic[0].revisionName)" > "$STATE_DIR/previous-revision" 2>/dev/null || : > "$STATE_DIR/previous-revision"
  echo "previous revision: $(cat "$STATE_DIR/previous-revision" | sed 's/^$/(none: first deploy)/')"
  local traffic_flag="--no-traffic --tag candidate"
  # A brand-new service cannot start without traffic: its first revision takes it. Later releases never do.
  [ -s "$STATE_DIR/previous-revision" ] || traffic_flag="--tag candidate"
  # shellcheck disable=SC2086
  gcloud run deploy "$SERVICE" --project "$PROJECT" --region "$REGION" --image "$IMAGE" --service-account "$RUNTIME_SA" --allow-unauthenticated --min-instances 0 --max-instances 2 --cpu 1 --memory 1Gi --concurrency 20 --timeout 300 --cpu-boost $traffic_flag --env-vars-file "$ROOT/deploy/service.env.yaml" --set-secrets "NEBIUS_API_KEY=contentbu-nebius-api-key:${NEBIUS_SECRET_VERSION},DATABASE_URL=contentbu-database-url:${DATABASE_SECRET_VERSION},PUBLIC_IP_HASH_KEY=contentbu-public-ip-hash-key:${PUBLIC_IP_SECRET_VERSION},JUDGES_CODE_HASHES=contentbu-judges-code-hashes:${JUDGES_SECRET_VERSION}"
  echo "rollback target after promote: $(cat "$STATE_DIR/previous-revision")"
}

candidate_url() {
  gcloud run services describe "$SERVICE" --project "$PROJECT" --region "$REGION" --format=json \
    | "$PY" -c 'import json,sys; d=json.load(sys.stdin); print(next(t["url"] for t in d["status"]["traffic"] if t.get("tag")=="candidate"))'
}

verify() {
  CURRENT_STEP=verify
  say "verify the candidate revision on its own URL"
  local url code
  url="$(candidate_url)"
  code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 60 "$url/api/demo-businesses")"
  echo "GET /api/demo-businesses -> $code"
  [ "$code" = "200" ]
}

promote() {
  CURRENT_STEP=promote
  say "promote: 100% of traffic to the latest revision"
  gcloud run services update-traffic "$SERVICE" --project "$PROJECT" --region "$REGION" --to-latest
  echo "to go back: gcloud run services update-traffic $SERVICE --to-revisions $(cat "$STATE_DIR/previous-revision" 2>/dev/null || echo PREVIOUS)=100 --region $REGION --project $PROJECT"
}

hosting() {
  CURRENT_STEP=hosting
  say "hosting (four sites)"
  "$ROOT/deploy/build_static.sh"
  (cd "$ROOT" && firebase deploy --only hosting --project "$PROJECT")
}

smoke() {
  CURRENT_STEP=smoke
  say "smoke check on $SITE_URL"
  local extra=()
  [ "${ALLOW_NO_DEMO:-0}" = "1" ] && extra+=(--allow-no-demo)
  "$PY" "$ROOT/deploy/smoke_check.py" "$SITE_URL" --agentbu "https://agentbu.web.app" --supportbu "https://supportbu.web.app" --reviewbu "https://reviewbu.web.app" "${extra[@]}"
}

run() {
  for step in "$@"; do
    case "$step" in
      preflight|build|migrate|deploy|verify|promote|hosting|smoke) "$step" ;;
      candidate) preflight; build; migrate; deploy; verify ;;
      all) preflight; build; migrate; deploy; verify; promote; hosting; smoke ;;
      *) echo "unknown step: $step" >&2; exit 2 ;;
    esac
  done
}

[ "$#" -gt 0 ] || { sed -n '2,15p' "${BASH_SOURCE[0]}"; exit 2; }
run "$@"
