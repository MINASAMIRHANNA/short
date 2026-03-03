#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-.env.pump_hunter_futures}"

cd "${ROOT_DIR}"

echo "[smoke] starting stack with ${ENV_FILE}"
docker compose --env-file "${ENV_FILE}" up -d --build redis pump_hunter_producer ai_gatekeeper nautilus_oms

echo "[smoke] wait for services"
sleep 12
docker compose ps

echo "[smoke] check OMS logs for GTD handling"
oms_logs="$(docker compose logs --no-color nautilus_oms 2>&1 || true)"
echo "${oms_logs}" | grep -E "entry expiry|gtd_min_ahead_sec" >/dev/null || {
  echo "[smoke] WARN: did not find GTD expiry log markers"
}
if echo "${oms_logs}" | grep -q -- "-5040"; then
  echo "[smoke] FAIL: found Binance -5040 in nautilus_oms logs"
  exit 1
fi

echo "[smoke] check AI gatekeeper logs for labeling/training"
ai_logs="$(docker compose logs --no-color ai_gatekeeper 2>&1 || true)"
echo "${ai_logs}" | grep -E "labels_computed|model loaded|model trained|train skipped" >/dev/null || {
  echo "[smoke] WARN: did not find expected AI label/train markers yet"
}

echo "[smoke] check current model directory"
docker compose exec ai_gatekeeper sh -lc 'ls -la /app/models/current/'

echo "[smoke] done"
