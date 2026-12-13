#!/usr/bin/env bash
# One-time Google Cloud bootstrap for Accord (P9-T4).
# Run interactively by the repository owner from a laptop with `gcloud` authenticated.
# Never commit service account JSON keys — this script configures Workload Identity Federation.
set -euo pipefail

: "${PROJECT_ID:?Set PROJECT_ID (e.g. export PROJECT_ID=my-accord-project)}"
: "${GITHUB_REPO:?Set GITHUB_REPO (e.g. export GITHUB_REPO=somu325/Accord)}"
REGION="${REGION:-asia-south1}"
AR_REPO="${AR_REPO:-accord}"
# Accord-specific names: a project may already have a shared "github-pool" trusting other repos,
# and `create ... || true` would silently keep that provider's repository condition.
WIF_POOL="${WIF_POOL:-accord-github}"
WIF_PROVIDER_ID="${WIF_PROVIDER_ID:-accord-github-oidc}"

echo "==> Configuring project ${PROJECT_ID} in ${REGION}"
gcloud config set project "${PROJECT_ID}"

echo "==> Enabling required Google Cloud APIs"
gcloud services enable \
  run.googleapis.com \
  artifactregistry.googleapis.com \
  firestore.googleapis.com \
  secretmanager.googleapis.com \
  iam.googleapis.com \
  iamcredentials.googleapis.com \
  aiplatform.googleapis.com

echo "==> Creating Artifact Registry repository '${AR_REPO}'"
gcloud artifacts repositories create "${AR_REPO}" \
  --repository-format=docker \
  --location="${REGION}" \
  --description="Accord container images" || true

echo "==> Creating separate Firestore Native databases (accord & mockbiz)"
gcloud firestore databases create --database="accord" --location="${REGION}" --type=firestore-native || true
gcloud firestore databases create --database="mockbiz" --location="${REGION}" --type=firestore-native || true

echo "==> Creating runtime and deploy service accounts"
for sa in accord-deploy accord-api-runtime accord-mockbiz-runtime; do
  gcloud iam service-accounts create "${sa}" --display-name="${sa}" || true
done

DEPLOY_SA="accord-deploy@${PROJECT_ID}.iam.gserviceaccount.com"
API_SA="accord-api-runtime@${PROJECT_ID}.iam.gserviceaccount.com"
MOCKBIZ_SA="accord-mockbiz-runtime@${PROJECT_ID}.iam.gserviceaccount.com"

for role in roles/run.admin roles/artifactregistry.writer roles/iam.serviceAccountUser; do
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${DEPLOY_SA}" --role="${role}" >/dev/null
done

for sa in "${API_SA}" "${MOCKBIZ_SA}"; do
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${sa}" --role="roles/datastore.user" >/dev/null
done

gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:${API_SA}" --role="roles/secretmanager.secretAccessor" >/dev/null
# Live voice on Vertex AI (GEMINI_BACKEND=vertex) runs as the api's own service account.
gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:${API_SA}" --role="roles/aiplatform.user" >/dev/null

echo "==> Creating Secret Manager secrets (populate values manually afterward)"
gcloud secrets create accord-jwt-secret --replication-policy="automatic" || true
gcloud secrets create accord-gemini-api-key --replication-policy="automatic" || true

echo "==> Configuring Workload Identity Federation for GitHub Actions (${GITHUB_REPO})"
gcloud iam workload-identity-pools create "${WIF_POOL}" \
  --location="global" --display-name="Accord GitHub Actions" || true

gcloud iam workload-identity-pools providers create-oidc "${WIF_PROVIDER_ID}" \
  --location="global" \
  --workload-identity-pool="${WIF_POOL}" \
  --display-name="Accord GitHub OIDC" \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository" \
  --attribute-condition="assertion.repository=='${GITHUB_REPO}'" \
  --issuer-uri="https://token.actions.githubusercontent.com" || true

PROJECT_NUMBER=$(gcloud projects describe "${PROJECT_ID}" --format="value(projectNumber)")
WIF_PROVIDER="projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${WIF_POOL}/providers/${WIF_PROVIDER_ID}"

gcloud iam service-accounts add-iam-policy-binding "${DEPLOY_SA}" \
  --role="roles/iam.workloadIdentityUser" \
  --member="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${WIF_POOL}/attribute.repository/${GITHUB_REPO}" >/dev/null

cat <<EOF

Bootstrap complete!
1. Populate secrets:
   openssl rand -hex 32 | gcloud secrets versions add accord-jwt-secret --data-file=-
   # only needed for gemini_mode=live:
   printf '%s' "\$GEMINI_API_KEY" | gcloud secrets versions add accord-gemini-api-key --data-file=-

2. Configure GitHub Actions repository settings:
   Secrets:
     GCP_WIF_PROVIDER = ${WIF_PROVIDER}
     GCP_DEPLOY_SA    = ${DEPLOY_SA}
   Variables:
     GCP_PROJECT_ID     = ${PROJECT_ID}
     GCP_AR_REPO        = ${AR_REPO}
     API_RUNTIME_SA     = ${API_SA}
     MOCKBIZ_RUNTIME_SA = ${MOCKBIZ_SA}

3. Deploy: GitHub Actions -> deploy -> Run workflow, or from this laptop:
   PROJECT_ID=${PROJECT_ID} REGION=${REGION} make deploy
EOF
