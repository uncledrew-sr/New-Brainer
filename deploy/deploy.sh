#!/usr/bin/env bash
set -euo pipefail

# New-Brainer Google Cloud Run Deployment Script
# Prerequisites:
# 1. gcloud CLI installed and authenticated (gcloud auth login)
# 2. Project ID set: gcloud config set project <PROJECT_ID>

PROJECT_ID="${GCP_PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || echo '')}"
REGION="${GCP_REGION:-asia-northeast3}"
REPO_NAME="${GCP_REPO_NAME:-new-brainer}"

if [ -z "$PROJECT_ID" ]; then
  echo "Error: GCP_PROJECT_ID is not set and could not be detected from gcloud config." >&2
  echo "Usage: GCP_PROJECT_ID=<your-project-id> GCP_REGION=asia-northeast3 ./deploy/deploy.sh" >&2
  exit 1
fi

IMAGE_TAG="${IMAGE_TAG:-$(git rev-parse --short HEAD 2>/dev/null || echo 'latest')}"
IMAGE_PREFIX="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO_NAME}"

echo "=================================================="
echo "New-Brainer Cloud Run Deployment"
echo "Project : ${PROJECT_ID}"
echo "Region  : ${REGION}"
echo "Tag     : ${IMAGE_TAG}"
echo "=================================================="

# Ensure required GCP APIs and Artifact Registry repo exist
echo "[1/4] Checking GCP services and Artifact Registry repository..."
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com >/dev/null 2>&1 || true

if ! gcloud artifacts repositories describe "${REPO_NAME}" --location="${REGION}" >/dev/null 2>&1; then
  echo "Creating Artifact Registry repository '${REPO_NAME}'..."
  gcloud artifacts repositories create "${REPO_NAME}" \
    --repository-format=docker \
    --location="${REGION}" \
    --description="New-Brainer container images"
fi

# Build and Push Backend Image via Cloud Build YAML
echo "[2/4] Building and pushing Backend image via Cloud Build..."
BACKEND_IMAGE="${IMAGE_PREFIX}/backend:${IMAGE_TAG}"
gcloud builds submit \
  --config="deploy/cloudbuild.backend.yaml" \
  --substitutions="_IMAGE=${BACKEND_IMAGE}" \
  .

# Build and Push Frontend Image via Cloud Build YAML
echo "[3/4] Building and pushing Frontend image via Cloud Build..."
FRONTEND_IMAGE="${IMAGE_PREFIX}/frontend:${IMAGE_TAG}"
gcloud builds submit \
  --config="deploy/cloudbuild.frontend.yaml" \
  --substitutions="_IMAGE=${FRONTEND_IMAGE}" \
  frontend/

# Deploy Backend to Cloud Run
echo "[4/4] Deploying Backend to Cloud Run..."
BACKEND_ENV_VARS="ALLOW_DEMO_AUTH=${ALLOW_DEMO_AUTH:-true},APP_ENV=production,TECH_SOURCE_APPROVED=true,GEMINI_MODEL=${GEMINI_MODEL:-gemini-3.5-flash-lite}"

CLOUDSQL_INSTANCE="${PROJECT_ID}:${REGION}:new-brainer-db"
BACKEND_EXTRA_ARGS=()
SECRET_MOUNTS=()

if gcloud secrets describe new-brainer-db-url --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "Attaching Cloud SQL instance '${CLOUDSQL_INSTANCE}' and Secret Manager 'new-brainer-db-url'..."
  BACKEND_EXTRA_ARGS+=(--add-cloudsql-instances="${CLOUDSQL_INSTANCE}")
  SECRET_MOUNTS+=("DATABASE_URL=new-brainer-db-url:latest")
elif [ -n "${DATABASE_URL:-}" ]; then
  BACKEND_ENV_VARS="${BACKEND_ENV_VARS},DATABASE_URL=${DATABASE_URL}"
fi

if gcloud secrets describe gemini-api-key --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "Mounting Secret Manager 'gemini-api-key'..."
  SECRET_MOUNTS+=("GEMINI_API_KEY=gemini-api-key:latest")
fi

if gcloud secrets describe scheduler-token --project="${PROJECT_ID}" >/dev/null 2>&1; then
  echo "Mounting Secret Manager 'scheduler-token'..."
  SECRET_MOUNTS+=("SCHEDULER_TOKEN=scheduler-token:latest")
fi

for extra_secret in "data-go-kr-api-key:DATA_GO_KR_API_KEY" "dart-api-key:DART_API_KEY" "finnhub-api-key:FINNHUB_API_KEY" "google-client-id:GOOGLE_CLIENT_ID"; do
  S_NAME="${extra_secret%%:*}"
  E_NAME="${extra_secret##*:}"
  if gcloud secrets describe "${S_NAME}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
    echo "Mounting Secret Manager '${S_NAME}'..."
    SECRET_MOUNTS+=("${E_NAME}=${S_NAME}:latest")
  fi
done

if [ ${#SECRET_MOUNTS[@]} -gt 0 ]; then
  SECRET_CSV=$(IFS=,; echo "${SECRET_MOUNTS[*]}")
  BACKEND_EXTRA_ARGS+=(--set-secrets="${SECRET_CSV}")
fi

gcloud run deploy new-brainer-backend \
  --image="${BACKEND_IMAGE}" \
  --region="${REGION}" \
  --platform=managed \
  --allow-unauthenticated \
  --no-cpu-throttling \
  --port=8080 \
  --set-env-vars="${BACKEND_ENV_VARS}" \
  "${BACKEND_EXTRA_ARGS[@]}"

BACKEND_URL=$(gcloud run services describe new-brainer-backend --region="${REGION}" --format='value(status.url)')
if [ -z "$BACKEND_URL" ]; then
  echo "Error: Failed to retrieve Backend URL after deployment." >&2
  exit 1
fi
echo "Backend deployed at: ${BACKEND_URL}"

# Deploy Frontend to Cloud Run
echo "Deploying Frontend to Cloud Run..."
gcloud run deploy new-brainer-frontend \
  --image="${FRONTEND_IMAGE}" \
  --region="${REGION}" \
  --platform=managed \
  --allow-unauthenticated \
  --port=8080 \
  --set-env-vars="API_URL=${BACKEND_URL},BACKEND_INTERNAL_URL=${BACKEND_URL},NEXT_PUBLIC_API_BASE_URL=${BACKEND_URL},NODE_ENV=production"

FRONTEND_URL=$(gcloud run services describe new-brainer-frontend --region="${REGION}" --format='value(status.url)')
if [ -z "$FRONTEND_URL" ]; then
  echo "Error: Failed to retrieve Frontend URL after deployment." >&2
  exit 1
fi
echo "Frontend deployed at: ${FRONTEND_URL}"

echo "=================================================="
echo "Deployment completed successfully!"
echo "Backend URL : ${BACKEND_URL}"
echo "Frontend URL: ${FRONTEND_URL}"
echo "=================================================="
