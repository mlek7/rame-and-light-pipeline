#!/usr/bin/env bash
# Idempotent, zero-cost-tuned GCP provisioning & deployment script for Frame & Light.
# Targets us-central1 (GCP Always Free tier region for Cloud Run, GCS, Firestore)
# and schedules exactly 3 Cloud Scheduler jobs (Always Free limit = 3 jobs/billing account).
#
# Usage:
#   export GCP_PROJECT_ID="your-gcp-project-id"
#   ./deploy/deploy.sh

set -euo pipefail

PROJECT_ID="${GCP_PROJECT_ID:?Set GCP_PROJECT_ID before running deploy.sh}"
REGION="${GCP_REGION:-us-central1}"
AR_REPO="${AR_REPO:-photo-pipeline}"
IMAGE_NAME="photo-pipeline"
IMAGE_URI="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/${IMAGE_NAME}:latest"
GCS_BUCKET="${GCS_BUCKET_NAME:-${PROJECT_ID}-photo-pipeline-media}"
TIMEZONE="Europe/Athens"

RUNTIME_SA_NAME="photo-pipeline-sa"
RUNTIME_SA="${RUNTIME_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
SCHEDULER_SA_NAME="photo-pipeline-scheduler"
SCHEDULER_SA="${SCHEDULER_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

echo "==> Configuring gcloud project: ${PROJECT_ID} (region: ${REGION})"
gcloud config set project "${PROJECT_ID}"

echo "==> Enabling required Google Cloud APIs..."
gcloud services enable \
  run.googleapis.com \
  cloudscheduler.googleapis.com \
  firestore.googleapis.com \
  secretmanager.googleapis.com \
  artifactregistry.googleapis.com \
  storage.googleapis.com \
  cloudbuild.googleapis.com \
  iamcredentials.googleapis.com

echo "==> Creating Artifact Registry repo (if missing)..."
if ! gcloud artifacts repositories describe "${AR_REPO}" --location="${REGION}" >/dev/null 2>&1; then
  gcloud artifacts repositories create "${AR_REPO}" \
    --repository-format=docker \
    --location="${REGION}" \
    --description="Frame & Light Autonomous Video Pipeline images"
fi

# Keep only the latest 1 image tag to minimize Artifact Registry storage cost
cat <<'EOF' > /tmp/ar_cleanup_policy.json
[
  {
    "name": "keep-latest-only",
    "action": {"type": "Keep"},
    "mostRecentVersions": {"keepCount": 1}
  }
]
EOF
gcloud artifacts repositories set-cleanup-policies "${AR_REPO}" \
  --location="${REGION}" \
  --policy=/tmp/ar_cleanup_policy.json \
  --no-dry-run >/dev/null || true
rm -f /tmp/ar_cleanup_policy.json

echo "==> Creating Cloud Storage bucket in ${REGION} with 30-day auto-delete (stays inside 5 GB Always Free)..."
if ! gcloud storage buckets describe "gs://${GCS_BUCKET}" >/dev/null 2>&1; then
  gcloud storage buckets create "gs://${GCS_BUCKET}" \
    --location="${REGION}" \
    --default-storage-class=STANDARD \
    --uniform-bucket-level-access
fi
cat <<'EOF' > /tmp/gcs_lifecycle.json
{
  "rule": [
    {
      "action": {"type": "Delete"},
      "condition": {"age": 30, "matchesPrefix": ["videos/"]}
    }
  ]
}
EOF
gcloud storage buckets update "gs://${GCS_BUCKET}" --lifecycle-file=/tmp/gcs_lifecycle.json
rm -f /tmp/gcs_lifecycle.json

echo "==> Initializing Firestore Native database in ${REGION} (if missing)..."
if ! gcloud firestore databases describe --database="(default)" >/dev/null 2>&1; then
  gcloud firestore databases create --location="${REGION}" --type=firestore-native
fi

echo "==> Creating least-privilege Service Accounts & IAM bindings..."
if ! gcloud iam service-accounts describe "${RUNTIME_SA}" >/dev/null 2>&1; then
  gcloud iam service-accounts create "${RUNTIME_SA_NAME}" \
    --display-name="Frame & Light Pipeline Runtime SA"
fi
if ! gcloud iam service-accounts describe "${SCHEDULER_SA}" >/dev/null 2>&1; then
  gcloud iam service-accounts create "${SCHEDULER_SA_NAME}" \
    --display-name="Frame & Light Cloud Scheduler Invoker SA"
fi

for ROLE in \
  roles/datastore.user \
  roles/storage.objectAdmin \
  roles/secretmanager.secretAccessor \
  roles/iam.serviceAccountTokenCreator; do
  gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
    --member="serviceAccount:${RUNTIME_SA}" \
    --role="${ROLE}" \
    --quiet >/dev/null
done

gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
  --member="serviceAccount:${SCHEDULER_SA}" \
  --role="roles/run.invoker" \
  --quiet >/dev/null

echo "==> Building & pushing container image via Cloud Build (Always Free: 120 build-min/day)..."
gcloud builds submit --tag "${IMAGE_URI}" .

COMMON_ENVS="PIPELINE_ENV=cloud,DRY_RUN=false,STATE_BACKEND=firestore,GCP_PROJECT_ID=${PROJECT_ID},GCS_BUCKET_NAME=${GCS_BUCKET},DAILY_SPEND_CAP_USD=0.0,AI_DISCLOSURE_ENABLED=true,TIMEZONE=${TIMEZONE},TTS_PROVIDER=auto,EDGE_TTS_VOICE=en-US-AndrewNeural,TIKTOK_MODE=inbox_draft,ALERT_BACKEND=gmail_smtp"

deploy_job() {
  local JOB_NAME="$1"
  local CMD_ARG="$2"
  local CPU="$3"
  local MEM="$4"
  local TIMEOUT="$5"
  local RETRIES="$6"

  echo "==> Deploying Cloud Run Job: ${JOB_NAME} (${CPU} vCPU, ${MEM}, max-retries=${RETRIES})..."
  gcloud run jobs deploy "${JOB_NAME}" \
    --image="${IMAGE_URI}" \
    --region="${REGION}" \
    --service-account="${RUNTIME_SA}" \
    --cpu="${CPU}" \
    --memory="${MEM}" \
    --task-timeout="${TIMEOUT}" \
    --max-retries="${RETRIES}" \
    --args="${CMD_ARG}" \
    --set-env-vars="${COMMON_ENVS}"
}

# 1) Weekly Research Job (lightweight)
deploy_job "photo-pipeline-research"  "research"  "1" "1Gi" "300s"  "1"
# 2) 4x/week Production + QA + Publishing Job (2 vCPU / 4GiB min; max-retries=0 prevents double-posts)
deploy_job "photo-pipeline-produce"   "produce"   "2" "4Gi" "900s"  "0"
# 3) Daily Analytics & Token-Health Job (lightweight)
deploy_job "photo-pipeline-analytics" "analytics" "1" "1Gi" "300s"  "1"

upsert_scheduler() {
  local SCHED_NAME="$1"
  local CRON_EXPR="$2"
  local JOB_NAME="$3"
  local URI="https://${REGION}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${PROJECT_ID}/jobs/${JOB_NAME}:run"

  echo "==> Configuring Cloud Scheduler job: ${SCHED_NAME} (${CRON_EXPR} ${TIMEZONE})..."
  if gcloud scheduler jobs describe "${SCHED_NAME}" --location="${REGION}" >/dev/null 2>&1; then
    gcloud scheduler jobs update http "${SCHED_NAME}" \
      --location="${REGION}" \
      --schedule="${CRON_EXPR}" \
      --time-zone="${TIMEZONE}" \
      --uri="${URI}" \
      --http-method=POST \
      --oauth-service-account-email="${SCHEDULER_SA}"
  else
    gcloud scheduler jobs create http "${SCHED_NAME}" \
      --location="${REGION}" \
      --schedule="${CRON_EXPR}" \
      --time-zone="${TIMEZONE}" \
      --uri="${URI}" \
      --http-method=POST \
      --oauth-service-account-email="${SCHEDULER_SA}"
  fi
}

# Exactly 3 Cloud Scheduler jobs = $0.00/mo Always Free
upsert_scheduler "photo-pipeline-weekly-research"  "0 6 * * 1"       "photo-pipeline-research"
upsert_scheduler "photo-pipeline-publish-4x"       "0 19 * * 1,3,5,0" "photo-pipeline-produce"
upsert_scheduler "photo-pipeline-daily-analytics"  "0 5 * * *"       "photo-pipeline-analytics"

echo ""
echo "✅ Deployment complete!"
echo "   Next: Run ./deploy/init_secrets.sh to upload your PIPELINE_SECRETS_JSON bundle and seed Firestore config."
echo "   Test a manual cloud run (after secrets are set):"
echo "     gcloud run jobs execute photo-pipeline-research --region=${REGION} --wait"
