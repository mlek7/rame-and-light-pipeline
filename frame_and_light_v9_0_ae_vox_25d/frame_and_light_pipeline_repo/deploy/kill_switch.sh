#!/usr/bin/env bash
# Emergency global kill switch for the autonomous pipeline (toggles Firestore config/system.enabled).
#
# Usage:
#   export GCP_PROJECT_ID="your-gcp-project-id"
#   ./deploy/kill_switch.sh off   # Immediately halts all scheduled jobs
#   ./deploy/kill_switch.sh on    # Re-enables scheduled runs

set -euo pipefail

PROJECT_ID="${GCP_PROJECT_ID:?Set GCP_PROJECT_ID}"
ACTION="${1:?Usage: ./deploy/kill_switch.sh <on|off>}"

if [[ "${ACTION}" != "on" && "${ACTION}" != "off" ]]; then
  echo "Invalid argument: ${ACTION}. Must be 'on' or 'off'." >&2
  exit 1
fi

ENABLED=$([[ "${ACTION}" == "on" ]] && echo "True" || echo "False")

python3 - <<PY
import os
from pipeline.state.store import FirestoreStore

store = FirestoreStore(project_id=os.environ["GCP_PROJECT_ID"])
cfg = store.get_system_config()
cfg.enabled = ${ENABLED}
store.save_system_config(cfg)
print(f"config/system.enabled set to {cfg.enabled}")
PY
