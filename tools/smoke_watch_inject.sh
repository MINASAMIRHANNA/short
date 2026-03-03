#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-.env.pump_hunter_futures}"
WATCH_KEY="${WATCH_KEY:-pump_hunter:watch}"
SIGNALS_KEY="${SIGNALS_KEY:-pump_hunter:signals}"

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
      AI_ENFORCE: "1"
      GK_PROB_THRESHOLD: "0.70"
      GK_FORCE_PROB: "0.99"
EOF

echo "[smoke-inject] starting services"
docker compose -f docker-compose.yml -f "${override_file}" --env-file "${ENV_FILE}" \
  up -d --build --force-recreate redis ai_gatekeeper pump_hunter_producer

sleep 20

candidate_id="smoke-inject-$(date +%s)"
now_ms="$(python3 - <<'PY'
import time
print(int(time.time() * 1000))
PY
)"
expire_ms="$((now_ms + 60000))"

cat > "${payload_file}" <<EOF
{"schema_version":"1","event_type":"ARM_WATCH","candidate_id":"${candidate_id}","ts_utc_ms":${now_ms},"source":"smoke_watch_inject.sh","symbol":"BTCUSDT","direction":"LONG","confidence":0.99,"score":0.99,"notional_usdt":120.0,"leverage":5,"entry":{"mode":"STOP_MARKET","trigger_price":50000.0,"max_entry_distance_pct":0.35,"expires_at_utc_ms":${expire_ms}},"exits":{"sl_pct":1.0,"tp_pct":2.0,"enable_tp":true,"enable_trailing":false,"trail_activate_pct":0.8,"trail_callback_rate":0.8,"working_type":"MARK_PRICE"},"ttl_sec":60,"trigger_price":50000.0,"filters_snapshot":{"funding_ok":true,"oi_ok":true,"arm_veto_reasons":[]},"features":{"score":0.99,"spread_bps":1.5},"meta":{"smoke":true}}
EOF

signals_len_before="$(docker compose exec -T redis redis-cli LLEN "${SIGNALS_KEY}" | tr -d '\r')"
echo "[smoke-inject] pushing candidate_id=${candidate_id} to ${WATCH_KEY}"
docker exec -i pump_hunter_redis redis-cli -x RPUSH "${WATCH_KEY}" < "${payload_file}" >/dev/null

sleep 20

signals_type="$(docker compose exec -T redis redis-cli TYPE "${SIGNALS_KEY}" | tr -d '\r')"
signals_len_after="$(docker compose exec -T redis redis-cli LLEN "${SIGNALS_KEY}" | tr -d '\r')"

echo "[smoke-inject] signals type=${signals_type} len_before=${signals_len_before} len_after=${signals_len_after}"

if ! docker compose logs --no-color ai_gatekeeper 2>&1 | grep -q "${candidate_id}"; then
  echo "[smoke-inject] FAIL: gatekeeper did not log candidate ${candidate_id}"
  exit 1
fi

if [[ "${signals_type}" != "list" ]]; then
  echo "[smoke-inject] FAIL: expected ${SIGNALS_KEY} type=list got ${signals_type}"
  exit 1
fi

if [[ "${signals_len_after}" -lt 1 ]]; then
  echo "[smoke-inject] FAIL: expected ${SIGNALS_KEY} LLEN >= 1"
  exit 1
fi

echo "[smoke-inject] PASS"
