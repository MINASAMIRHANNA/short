#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-.env.pump_hunter_futures}"

cd "${ROOT_DIR}"

echo "[smoke-gtd] starting services"
docker compose --env-file "${ENV_FILE}" up -d --build redis pump_hunter_producer nautilus_oms
sleep 10

echo "[smoke-gtd] publishing synthetic ARM_ENTRY"
docker compose exec -T pump_hunter_producer \
  python tools/publish_test_signal.py --symbol BTCUSDT --direction LONG --notional-usdt 120 --expires-sec 60

echo "[smoke-gtd] waiting for OMS logs"
sleep 30

logs="$(docker compose logs --no-color nautilus_oms 2>&1 || true)"

if echo "${logs}" | grep -Eq -- "-5040|goodTillDate timestamp must be greater"; then
  echo "[smoke-gtd] FAIL: detected Binance goodTillDate rejection (-5040)"
  exit 1
fi
if echo "${logs}" | grep -Eiq "OrderRejected.*goodTillDate"; then
  echo "[smoke-gtd] FAIL: detected OrderRejected goodTillDate"
  exit 1
fi

last_gtd="$(echo "${logs}" | grep -E "entry gtd submit" | tail -n 1 || true)"
if [[ -n "${last_gtd}" ]]; then
  delta="$(echo "${last_gtd}" | sed -n 's/.*delta_sec=\([0-9.]*\).*/\1/p' | tail -n 1)"
  if [[ -n "${delta}" ]]; then
    awk -v d="${delta}" 'BEGIN { if (d+0 < 610) exit 1; }' || {
      echo "[smoke-gtd] FAIL: delta_sec=${delta} expected >= 610"
      exit 1
    }
    echo "[smoke-gtd] PASS: GTD delta_sec=${delta}"
  else
    echo "[smoke-gtd] WARN: could not parse delta_sec from line: ${last_gtd}"
  fi
else
  if echo "${logs}" | grep -qi "dry_run=true"; then
    echo "[smoke-gtd] WARN: OMS running in DRY_RUN, GTD submit path was not exercised"
  else
    echo "[smoke-gtd] WARN: no 'entry gtd submit' line found"
  fi
fi

echo "[smoke-gtd] PASS: no -5040 detected"
