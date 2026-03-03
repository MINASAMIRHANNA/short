#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-.env.pump_hunter_futures}"
WATCH_KEY="${WATCH_KEY:-pump_hunter:watch}"
SIGNALS_KEY="${SIGNALS_KEY:-pump_hunter:signals}"
SMOKE_AI_ENFORCE="${SMOKE_AI_ENFORCE:-0}"

cd "${ROOT_DIR}"

override_file="$(mktemp)"
payload_file="$(mktemp)"
cleanup() {
  rm -f "${override_file}" "${payload_file}"
}
trap cleanup EXIT

cat > "${override_file}" <<EOF
services:
  ai_gatekeeper:
    environment:
      AI_ENFORCE: "${SMOKE_AI_ENFORCE}"
EOF

echo "[smoke-watch] starting stack (AI_ENFORCE=${SMOKE_AI_ENFORCE})"
docker compose -f docker-compose.yml -f "${override_file}" --env-file "${ENV_FILE}" \
  up -d --build --force-recreate redis ai_gatekeeper pump_hunter_producer

echo "[smoke-watch] warmup"
sleep 20

watch_type_before="$(docker compose exec -T redis redis-cli TYPE "${WATCH_KEY}" | tr -d '\r')"
signals_type_before="$(docker compose exec -T redis redis-cli TYPE "${SIGNALS_KEY}" | tr -d '\r')"
watch_len_before="$(docker compose exec -T redis redis-cli LLEN "${WATCH_KEY}" | tr -d '\r')"
signals_len_before="$(docker compose exec -T redis redis-cli LLEN "${SIGNALS_KEY}" | tr -d '\r')"

echo "[smoke-watch] before type/watch=${watch_type_before} len/watch=${watch_len_before} type/signals=${signals_type_before} len/signals=${signals_len_before}"

candidate_id="smoke-watch-$(date +%s)"
python3 - <<PY > "${payload_file}"
import json
import time

now_ms = int(time.time() * 1000)
payload = {
    "schema_version": "1",
    "event_type": "ARM_WATCH",
    "candidate_id": "${candidate_id}",
    "ts_utc_ms": now_ms,
    "source": "smoke_watch_queue.sh",
    "symbol": "BTCUSDT",
    "direction": "LONG",
    "confidence": 0.99,
    "score": 0.99,
    "notional_usdt": 120.0,
    "leverage": 5,
    "entry": {
        "mode": "STOP_MARKET",
        "trigger_price": 50000.0,
        "max_entry_distance_pct": 0.35,
        "expires_at_utc_ms": now_ms + 60_000,
    },
    "exits": {
        "sl_pct": 1.0,
        "tp_pct": 2.0,
        "enable_tp": True,
        "enable_trailing": False,
        "trail_activate_pct": 0.8,
        "trail_callback_rate": 0.8,
        "working_type": "MARK_PRICE",
    },
    "ttl_sec": 60,
    "trigger_price": 50000.0,
    "filters_snapshot": {"funding_ok": True, "oi_ok": True},
    "features": {"score": 0.99, "spread_bps": 1.5},
    "meta": {"smoke": True},
}
print(json.dumps(payload, separators=(",", ":")))
PY

echo "[smoke-watch] inject synthetic watch candidate_id=${candidate_id}"
docker compose exec -T redis redis-cli -x RPUSH "${WATCH_KEY}" < "${payload_file}" >/dev/null

sleep 20

watch_type_after="$(docker compose exec -T redis redis-cli TYPE "${WATCH_KEY}" | tr -d '\r')"
signals_type_after="$(docker compose exec -T redis redis-cli TYPE "${SIGNALS_KEY}" | tr -d '\r')"
watch_len_after="$(docker compose exec -T redis redis-cli LLEN "${WATCH_KEY}" | tr -d '\r')"
signals_len_after="$(docker compose exec -T redis redis-cli LLEN "${SIGNALS_KEY}" | tr -d '\r')"

echo "[smoke-watch] after  type/watch=${watch_type_after} len/watch=${watch_len_after} type/signals=${signals_type_after} len/signals=${signals_len_after}"

if ! docker compose logs --no-color ai_gatekeeper 2>&1 | grep -q "${candidate_id}"; then
  echo "[smoke-watch] FAIL: ai_gatekeeper logs did not show candidate ${candidate_id}"
  exit 1
fi

if [[ "${SMOKE_AI_ENFORCE}" == "0" ]]; then
  if [[ "${signals_len_after}" -le "${signals_len_before}" ]]; then
    echo "[smoke-watch] FAIL: expected signals queue to increase when AI_ENFORCE=0"
    exit 1
  fi
fi

echo "[smoke-watch] ai_store diagnostics"
docker compose exec -T ai_gatekeeper python ai_store_diag.py --db /app/state/pump_ai.sqlite

echo "[smoke-watch] PASS"
