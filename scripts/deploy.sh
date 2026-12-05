#!/usr/bin/env bash
# Deploy Kural (T17): ops-mock + relay on Cloud Run, web on Firebase Hosting.
#
#   ./scripts/deploy.sh iam | mock | relay | web | ttl | urls | all
#
# Run from Git Bash (Windows; or .\scripts\deploy.ps1 <target> from PowerShell) or Cloud Shell.
# Needs: gcloud (logged in as a project owner), firebase CLI (logged in), node/npm, web/.env
# (Firebase web config), and .env.deploy (copy .env.deploy.example). Every step is idempotent.
# Details, rollback and cost notes: docs/deploy.md.
set -euo pipefail
cd "$(dirname "$0")/.."

[[ -f .env.deploy ]] || { echo "Missing .env.deploy: copy .env.deploy.example and fill it in." >&2; exit 1; }
set -a
# shellcheck disable=SC1090
source <(tr -d '\r' < .env.deploy)   # tolerate CRLF files saved on Windows
set +a
: "${PROJECT:?}" "${REGION:?}"

REPO="kural"
REGISTRY="${REGION}-docker.pkg.dev/${PROJECT}/${REPO}"
SA_RELAY="kural-relay@${PROJECT}.iam.gserviceaccount.com"
SA_MOCK="kural-mock@${PROJECT}.iam.gserviceaccount.com"
SA_BUILD="kural-build@${PROJECT}.iam.gserviceaccount.com"
BUILD_BUCKET="gs://${PROJECT}_cloudbuild"
MOCK_PROXY_URL="http://localhost:8081"   # ops-mock is private: SR links open via `gcloud run services proxy`
TAG="$(git rev-parse --short HEAD)-$(date +%Y%m%d%H%M%S)"

gc() { gcloud --project "$PROJECT" --quiet "$@"; }
say() { printf '\n== %s\n' "$*"; }
service_url() { gc run services describe "$1" --region "$REGION" --format 'value(status.url)'; }

ensure_sa() {
  gc iam service-accounts describe "$1@${PROJECT}.iam.gserviceaccount.com" >/dev/null 2>&1 \
    || gc iam service-accounts create "$1" --display-name "$2"
}

grant_project() {  # grant_project <member-email> <role>
  gc projects add-iam-policy-binding "$PROJECT" --member "serviceAccount:$1" --role "$2" \
    --condition None --format none
}

cmd_iam() {
  say "APIs"
  gc services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
    aiplatform.googleapis.com firestore.googleapis.com iamcredentials.googleapis.com \
    firebasehosting.googleapis.com

  say "Service accounts (least privilege; no editor/owner)"
  ensure_sa kural-relay "Kural relay (Cloud Run)"
  ensure_sa kural-mock "Kural ops-mock (Cloud Run)"
  ensure_sa kural-build "Kural image builds (Cloud Build)"
  grant_project "$SA_RELAY" roles/aiplatform.user   # Live API + embeddings
  grant_project "$SA_RELAY" roles/datastore.user    # sessions, pending actions, metrics, kb_chunks
  grant_project "$SA_MOCK" roles/datastore.user     # services, line state, SRs, remote actions
  grant_project "$SA_BUILD" roles/logging.logWriter
  # roles/run.invoker for the relay is granted on the ops-mock service itself (cmd_mock).

  say "Artifact Registry repo '$REPO' + build bucket"
  gc artifacts repositories describe "$REPO" --location "$REGION" >/dev/null 2>&1 \
    || gc artifacts repositories create "$REPO" --repository-format docker --location "$REGION"
  gc artifacts repositories add-iam-policy-binding "$REPO" --location "$REGION" \
    --member "serviceAccount:$SA_BUILD" --role roles/artifactregistry.writer --format none
  gc storage buckets describe "$BUILD_BUCKET" >/dev/null 2>&1 \
    || gc storage buckets create "$BUILD_BUCKET" --location "$REGION" --uniform-bucket-level-access
  gc storage buckets add-iam-policy-binding "$BUILD_BUCKET" \
    --member "serviceAccount:$SA_BUILD" --role roles/storage.objectViewer --format none
}

build() {  # build <image-name> <dockerfile>  -> prints nothing; image is $REGISTRY/<name>:$TAG
  say "Build $1 ($2) -> $REGISTRY/$1:$TAG"
  gc builds submit --config cloudbuild.yaml \
    --service-account "projects/${PROJECT}/serviceAccounts/${SA_BUILD}" \
    --substitutions "_DOCKERFILE=$2,_IMAGE=${REGISTRY}/$1:${TAG}" .
}

cmd_mock() {
  build ops-mock Dockerfile.ops_mock
  local env_file=".env.deploy.run.yaml"   # gitignored + not uploaded (.env.*)
  cat > "$env_file" <<EOF
GOOGLE_CLOUD_PROJECT: "${PROJECT}"
FIRESTORE_DATABASE: "${FIRESTORE_DATABASE:-(default)}"
OPS_MOCK_PUBLIC_URL: "${MOCK_PROXY_URL}"
LOG_LEVEL: "${LOG_LEVEL:-INFO}"
EOF
  say "Deploy ops-mock (private: IAM invoker only)"
  gc run deploy ops-mock --image "${REGISTRY}/ops-mock:${TAG}" --region "$REGION" \
    --service-account "$SA_MOCK" --no-allow-unauthenticated --env-vars-file "$env_file" \
    --cpu 1 --memory 512Mi --min-instances 0 --max-instances 2
  rm -f "$env_file"
  gc run services add-iam-policy-binding ops-mock --region "$REGION" \
    --member "serviceAccount:$SA_RELAY" --role roles/run.invoker --format none
}

cmd_relay() {
  local mock_url; mock_url="$(service_url ops-mock)"
  [[ -n "$mock_url" ]] || { echo "Deploy ops-mock first (./scripts/deploy.sh mock)." >&2; exit 1; }
  local origins="https://${PROJECT}.web.app,https://${PROJECT}.firebaseapp.com"
  [[ -n "${EXTRA_ORIGINS:-}" ]] && origins="${origins},${EXTRA_ORIGINS}"
  if [[ "${SR_BACKEND:-mock}" == "sheets" && -z "${SHEETS_SPREADSHEET_ID:-}" ]]; then
    echo "SR_BACKEND=sheets needs SHEETS_SPREADSHEET_ID in .env.deploy." >&2; exit 1
  fi
  build relay Dockerfile.relay
  local env_file=".env.deploy.run.yaml"   # gitignored + not uploaded (.env.*)
  # --env-vars-file REPLACES all env vars, so nothing stale (e.g. an emulator host) survives.
  cat > "$env_file" <<EOF
GOOGLE_CLOUD_PROJECT: "${PROJECT}"
GOOGLE_CLOUD_LOCATION: "${REGION}"
RUN_REGION: "${REGION}"
FIREBASE_PROJECT_ID: "${PROJECT}"
FIRESTORE_DATABASE: "${FIRESTORE_DATABASE:-(default)}"
LIVE_MODEL_ID: "${LIVE_MODEL_ID}"
LIVE_VOICE_NAME: "${LIVE_VOICE_NAME:-}"
EMBEDDING_MODEL_ID: "${EMBEDDING_MODEL_ID}"
EMBEDDING_DIM: "${EMBEDDING_DIM}"
PROMPT_LIVE_SYSTEM: "${PROMPT_LIVE_SYSTEM}"
VAD_SILENCE_MS: "${VAD_SILENCE_MS:-500}"
TOOL_TIMEOUT_S: "${TOOL_TIMEOUT_S:-3}"
STORE_TRANSCRIPTS: "${STORE_TRANSCRIPTS:-true}"
LOG_LEVEL: "${LOG_LEVEL:-INFO}"
ALLOWED_ORIGINS: "${origins}"
OPS_MOCK_URL: "${mock_url}"
OPS_MOCK_PUBLIC_URL: "${MOCK_PROXY_URL}"
SR_BACKEND: "${SR_BACKEND:-mock}"
SHEETS_SPREADSHEET_ID: "${SHEETS_SPREADSHEET_ID:-}"
STOCK_BACKEND: "mock"
NETOPS_BACKEND: "mock"
EOF
  say "Deploy kural-relay (public; the app checks Firebase ID tokens)"
  gc run deploy kural-relay --image "${REGISTRY}/relay:${TAG}" --region "$REGION" \
    --service-account "$SA_RELAY" --allow-unauthenticated --env-vars-file "$env_file" \
    --timeout 3600 --session-affinity --concurrency 20 --cpu 1 --memory 1Gi \
    --min-instances "${RELAY_MIN_INSTANCES:-0}" --max-instances "${RELAY_MAX_INSTANCES:-3}"
  rm -f "$env_file"
  if gc run services describe kural-relay --region "$REGION" --format json | grep -q EMULATOR_HOST; then
    echo "ERROR: an *_EMULATOR_HOST variable is set on kural-relay" >&2; exit 1
  fi
  local url; url="$(service_url kural-relay)"
  say "Health check: $url/health"
  curl -fsS "$url/health" && echo
}

cmd_web() {
  local url; url="$(service_url kural-relay)"
  [[ -n "$url" ]] || { echo "Deploy the relay first (./scripts/deploy.sh relay)." >&2; exit 1; }
  [[ -f web/.env ]] || { echo "Missing web/.env (Firebase web config): copy web/.env.example." >&2; exit 1; }
  local ws="wss://${url#https://}/ws"
  say "Build web with VITE_RELAY_WS_URL=$ws"
  # A process env var wins over web/.env in Vite; VITE_FIREBASE_AUTH_EMULATOR_HOST is dev-only.
  (cd web && VITE_RELAY_WS_URL="$ws" VITE_FIREBASE_AUTH_EMULATOR_HOST="" npm run build)
  say "Firebase deploy: hosting + Firestore rules (deny all client access)"
  firebase deploy --project "$PROJECT" --only hosting,firestore:rules --non-interactive
}

cmd_ttl() {
  say "Firestore TTL on pending_actions.expires_at (deletion runs within ~24 h of expiry)"
  gc firestore fields ttls update expires_at --collection-group pending_actions \
    --database "${FIRESTORE_DATABASE:-(default)}" --enable-ttl --async
}

cmd_urls() {
  say "URLs"
  echo "Web:      https://${PROJECT}.web.app"
  echo "Relay:    $(service_url kural-relay)   (WS: /ws, health: /health)"
  echo "ops-mock: $(service_url ops-mock)   (private; demo UI: gcloud run services proxy ops-mock --region ${REGION} --port 8081, then ${MOCK_PROXY_URL}/ui/service-requests)"
}

case "${1:-}" in
  iam) cmd_iam ;;
  mock) cmd_mock ;;
  relay) cmd_relay ;;
  web) cmd_web ;;
  ttl) cmd_ttl ;;
  urls) cmd_urls ;;
  all) cmd_iam; cmd_mock; cmd_relay; cmd_web; cmd_ttl; cmd_urls ;;
  *) echo "usage: $0 iam|mock|relay|web|ttl|urls|all" >&2; exit 2 ;;
esac
