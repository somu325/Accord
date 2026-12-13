#!/usr/bin/env bash
# Build the prod images, push them to Artifact Registry and deploy the three Cloud Run services.
# One script for both entry points: .github/workflows/deploy.yml (WIF identity) and `make deploy`
# on the owner's laptop (Docker running + `gcloud auth login`). Run infra/setup-gcp.sh once first.
set -euo pipefail

: "${PROJECT_ID:?Set PROJECT_ID (e.g. export PROJECT_ID=my-accord-project)}"
REGION="${REGION:-asia-south1}"
AR_REPO="${AR_REPO:-accord}"
ACCORD_ENV="${ACCORD_ENV:-demo}"
GEMINI_MODE="${GEMINI_MODE:-fake}"
# vertex = Vertex AI as the api's service account, billed to the project (no key to manage).
# api_key = Gemini Developer API with the key in Secret Manager (needs AI Studio credits).
GEMINI_BACKEND="${GEMINI_BACKEND:-vertex}"
GEMINI_VERTEX_LOCATION="${GEMINI_VERTEX_LOCATION:-us-central1}"
if [[ "${GEMINI_BACKEND}" == "vertex" ]]; then
  GEMINI_LIVE_MODEL="${GEMINI_LIVE_MODEL:-gemini-live-2.5-flash-native-audio}"
else
  GEMINI_LIVE_MODEL="${GEMINI_LIVE_MODEL:-gemini-2.5-flash-native-audio-preview-12-2025}"
fi
# Same anchor as docker-compose.yml so the hosted demo matches the seeded dates (ignored when prod).
DEMO_CLOCK_ANCHOR="${DEMO_CLOCK_ANCHOR:-2026-12-04T04:30:00Z}"
API_FIRESTORE_DB="${API_FIRESTORE_DB:-accord}"
MOCKBIZ_FIRESTORE_DB="${MOCKBIZ_FIRESTORE_DB:-mockbiz}"
API_RUNTIME_SA="${API_RUNTIME_SA:-accord-api-runtime@${PROJECT_ID}.iam.gserviceaccount.com}"
MOCKBIZ_RUNTIME_SA="${MOCKBIZ_RUNTIME_SA:-accord-mockbiz-runtime@${PROJECT_ID}.iam.gserviceaccount.com}"
IMAGE_TAG="${IMAGE_TAG:-$(git rev-parse --short HEAD)}"

case "${ACCORD_ENV}" in demo | prod) ;; *) echo "ACCORD_ENV must be demo or prod" >&2; exit 1 ;; esac
case "${GEMINI_MODE}" in fake | live) ;; *) echo "GEMINI_MODE must be fake or live" >&2; exit 1 ;; esac
case "${GEMINI_BACKEND}" in vertex | api_key) ;; *) echo "GEMINI_BACKEND must be vertex or api_key" >&2; exit 1 ;; esac

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REGISTRY="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}"
RUN_FLAGS=(--project="${PROJECT_ID}" --region="${REGION}" --platform=managed --quiet)

image() { echo "${REGISTRY}/$1:${IMAGE_TAG}"; }

service_url() {
  gcloud run services describe "$1" --project="${PROJECT_ID}" --region="${REGION}" \
    --format='value(status.url)'
}

echo "==> Building and pushing images (${IMAGE_TAG}) to ${REGISTRY}"
gcloud auth configure-docker "${REGION}-docker.pkg.dev" --quiet
for app in mockbiz api web; do
  docker build --platform=linux/amd64 --target prod -t "$(image "${app}")" "${ROOT}/apps/${app}"
  docker push "$(image "${app}")"
done

echo "==> Deploying accord-mockbiz (private)"
gcloud run deploy accord-mockbiz "${RUN_FLAGS[@]}" \
  --image="$(image mockbiz)" \
  --no-allow-unauthenticated \
  --service-account="${MOCKBIZ_RUNTIME_SA}" \
  --port=8100 \
  --set-env-vars="ACCORD_ENV=${ACCORD_ENV},STORAGE_BACKEND=firestore,GOOGLE_CLOUD_PROJECT=${PROJECT_ID},FIRESTORE_DATABASE=${MOCKBIZ_FIRESTORE_DB},SEED_ON_STARTUP=true"
MOCKBIZ_URL="$(service_url accord-mockbiz)"

# The api calls mockbiz with an ID token for its runtime service account; Cloud Run checks this role.
gcloud run services add-iam-policy-binding accord-mockbiz "${RUN_FLAGS[@]}" \
  --member="serviceAccount:${API_RUNTIME_SA}" --role="roles/run.invoker" >/dev/null

echo "==> Deploying accord-api"
API_SECRETS="JWT_SECRET=accord-jwt-secret:latest"
if [[ "${GEMINI_MODE}" == "live" && "${GEMINI_BACKEND}" == "api_key" ]]; then
  API_SECRETS="${API_SECRETS},GEMINI_API_KEY=accord-gemini-api-key:latest"
fi
gcloud run deploy accord-api "${RUN_FLAGS[@]}" \
  --image="$(image api)" \
  --allow-unauthenticated \
  --service-account="${API_RUNTIME_SA}" \
  --port=8000 \
  --timeout=3600 \
  --set-env-vars="ACCORD_ENV=${ACCORD_ENV},STORAGE_BACKEND=firestore,GOOGLE_CLOUD_PROJECT=${PROJECT_ID},FIRESTORE_DATABASE=${API_FIRESTORE_DB},MOCKBIZ_URL=${MOCKBIZ_URL},MOCKBIZ_AUTH=google_id_token,GEMINI_MODE=${GEMINI_MODE},GEMINI_BACKEND=${GEMINI_BACKEND},GEMINI_VERTEX_LOCATION=${GEMINI_VERTEX_LOCATION},GEMINI_LIVE_MODEL=${GEMINI_LIVE_MODEL},DEMO_CLOCK_ANCHOR=${DEMO_CLOCK_ANCHOR},SEED_ON_STARTUP=true" \
  --set-secrets="${API_SECRETS}"
API_URL="$(service_url accord-api)"

echo "==> Deploying accord-web (nginx forwards /api to ${API_URL})"
gcloud run deploy accord-web "${RUN_FLAGS[@]}" \
  --image="$(image web)" \
  --allow-unauthenticated \
  --port=8080 \
  --timeout=3600 \
  --set-env-vars="API_UPSTREAM=${API_URL}"
WEB_URL="$(service_url accord-web)"

echo "Accord web: ${WEB_URL}"
echo "Accord api: ${API_URL}"
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  {
    echo "Deployed Accord Web: ${WEB_URL}"
    echo "Deployed Accord API: ${API_URL}"
  } >>"${GITHUB_STEP_SUMMARY}"
fi
