#!/usr/bin/env bash
# Zero-cost Secret Manager & Firestore initializer.
# Packs all credentials into ONE secret (PIPELINE_SECRETS_JSON = 1 active version <= 6 Always Free limit).
#
# Usage:
#   1. Copy deploy/secrets.template.json to /tmp/secrets.json and fill in your credentials
#   2. export GCP_PROJECT_ID="your-gcp-project-id"
#   3. ./deploy/init_secrets.sh /tmp/secrets.json
#   4. rm -f /tmp/secrets.json

set -euo pipefail

PROJECT_ID="${GCP_PROJECT_ID:?Set GCP_PROJECT_ID}"
SECRETS_FILE="${1:?Pass path to local JSON secrets file (e.g. /tmp/secrets.json)}"
SECRET_NAME="PIPELINE_SECRETS_JSON"

if [[ ! -f "${SECRETS_FILE}" ]]; then
  echo "Error: Secrets file not found: ${SECRETS_FILE}" >&2
  exit 1
fi

# Validate JSON syntax locally before upload
python3 -c "import json, sys; json.load(open(sys.argv[1]))" "${SECRETS_FILE}"

if ! gcloud secrets describe "${SECRET_NAME}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  gcloud secrets create "${SECRET_NAME}" \
    --project="${PROJECT_ID}" \
    --replication-policy="automatic"
fi

echo "==> Adding latest secret version to ${SECRET_NAME}..."
gcloud secrets versions add "${SECRET_NAME}" \
  --project="${PROJECT_ID}" \
  --data-file="${SECRETS_FILE}"

# Destroy older versions so active version count stays strictly at 1 ($0.00 Always Free!)
OLD_VERSIONS=$(gcloud secrets versions list "${SECRET_NAME}" \
  --project="${PROJECT_ID}" \
  --filter="state=ENABLED" \
  --format="value(name)" | tail -n +2 || true)

for VER in ${OLD_VERSIONS}; do
  echo "==> Destroying superseded secret version ${VER} to stay at 1 active version..."
  gcloud secrets versions destroy "${VER}" --secret="${SECRET_NAME}" --project="${PROJECT_ID}" --quiet || true
done

echo "==> Seeding Firestore config/system (enabled=true, daily_spend_cap_usd=0.0, ai_disclosure_enabled=true)..."
python3 - <<'PY'
import os
from pipeline.state.models import RankingWeights, SystemConfig
from pipeline.state.store import FirestoreStore

store = FirestoreStore(project_id=os.environ["GCP_PROJECT_ID"])
store.save_system_config(
    SystemConfig(
        enabled=True,
        daily_spend_cap_usd=0.0,
        max_daily_publishes_per_platform=2,
        ai_disclosure_enabled=True,
        active_tts_provider="auto",
        tiktok_mode="inbox_draft",
    )
)
store.save_ranking_weights(RankingWeights())
print("Firestore config/system and config/ranking_weights initialized.")
PY

echo "✅ Secret bundle uploaded & Firestore seeded! Remember to delete ${SECRETS_FILE} now."
