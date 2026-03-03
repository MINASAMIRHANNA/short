#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[smoke_train_not_ready] ensuring services"
docker compose up -d redis
docker compose up -d --force-recreate ai_gatekeeper

echo "[smoke_train_not_ready] preparing empty db"
docker compose exec -T ai_gatekeeper sh -lc 'rm -f /tmp/pump_ai_empty.sqlite && python - <<"PY"
from ai_store import PumpAIStore
s = PumpAIStore("/tmp/pump_ai_empty.sqlite")
s.close()
print("empty_db_ready", True)
PY'

echo "[smoke_train_not_ready] running one-shot train_now without force"
set +e
out="$(docker compose exec -T ai_gatekeeper \
  env AI_DATA_PATH=/tmp/pump_ai_empty.sqlite \
      AI_MODEL_PATH=/tmp/models/current/model.pkl \
      AI_MODEL_VERSION_PATH=/tmp/models/current/version.json \
  python -m ai_gatekeeper train_now --min-samples 50 --min-pos 5 2>&1)"
status=$?
set -e
printf '%s\n' "$out"

if [ "$status" -ne 2 ]; then
  echo "[smoke_train_not_ready] FAIL: expected exit=2 got $status"
  exit 1
fi

if ! printf '%s\n' "$out" | grep -q "model_not_ready"; then
  echo "[smoke_train_not_ready] FAIL: expected model_not_ready output"
  exit 1
fi

echo "[smoke_train_not_ready] PASS"
