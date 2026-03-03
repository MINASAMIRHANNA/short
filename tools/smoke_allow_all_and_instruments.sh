#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-.env.pump_hunter_futures}"

cd "${ROOT_DIR}"

echo "[smoke] starting redis + producer + nautilus_oms with ${ENV_FILE}"
docker compose --env-file "${ENV_FILE}" up -d --build redis pump_hunter_producer nautilus_oms

echo "[smoke] waiting for nautilus_oms container to be running..."
for _ in $(seq 1 30); do
  if docker compose ps --status running nautilus_oms | grep -q "nautilus_oms"; then
    break
  fi
  sleep 2
done

echo "[smoke] docker compose ps"
docker compose ps

echo "[smoke] health endpoint"
curl -fsS "http://localhost:8080/health" || true
echo

echo "[smoke] validating OMS startup logs"
oms_logs="$(docker compose logs --no-color nautilus_oms 2>&1 || true)"
echo "${oms_logs}" | grep -E "\\[OMS\\] instrument loading mode=" >/dev/null
if echo "${oms_logs}" | grep -q "No loading configured"; then
  echo "[smoke] FAIL: found instrument-provider warning 'No loading configured'"
  exit 1
fi
echo "[smoke] OMS instrument loading logs look good"

echo "[smoke] validating producer futures universe filter logs"
producer_logs="$(docker compose logs --no-color pump_hunter_producer 2>&1 || true)"
echo "${producer_logs}" | grep -E "\\[universe\\] futures_filter before=" >/dev/null
echo "[smoke] producer futures filter logs found"

echo "[smoke] done"
