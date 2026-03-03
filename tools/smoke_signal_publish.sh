#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-.env.pump_hunter_futures}"
WATCH_KEY="${WATCH_KEY:-pump_hunter:watch}"
SIGNALS_KEY="${SIGNALS_KEY:-pump_hunter:signals}"

cd "${ROOT_DIR}"

phase_override_file() {
  local mode="$1"
  local f
  f="$(mktemp)"
  if [[ "${mode}" == "fallback" ]]; then
    cat > "${f}" <<'EOF'
services:
  ai_gatekeeper:
    environment:
      AI_ENFORCE: "1"
      GK_WATCH_SCORE_THRESHOLD: "0.70"
      GK_PROB_THRESHOLD: "0.70"
      GK_ENFORCE_MIN_POS: "9999"
      GK_ENFORCE_MIN_SAMPLES: "9999"
      GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY: "1"
      GK_FORCE_PROB: ""
EOF
  else
    cat > "${f}" <<'EOF'
services:
  ai_gatekeeper:
    environment:
      AI_ENFORCE: "1"
      GK_WATCH_SCORE_THRESHOLD: "0.70"
      GK_PROB_THRESHOLD: "0.70"
      GK_ENFORCE_MIN_POS: "1"
      GK_ENFORCE_MIN_SAMPLES: "1"
      GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY: "0"
      GK_FORCE_PROB: "0.99"
EOF
  fi
  echo "${f}"
}

signals_len() {
  docker compose exec -T redis redis-cli LLEN "${SIGNALS_KEY}" | tr -d '\r'
}

ensure_stub_trained_model() {
  docker compose exec -T ai_gatekeeper python3 - <<'PY'
import json
import os
import pickle
import time

model_path = "/app/models/current/model.pkl"
version_path = "/app/models/current/version.json"
os.makedirs(os.path.dirname(model_path), exist_ok=True)
now_ms = int(time.time() * 1000)
payload = {
    "model": None,
    "model_type": "stub",
    "model_version": "stub-smoke-v1",
    "feature_keys": [],
    "created_ts_ms": now_ms,
    "metrics": {
        "samples": 1,
        "train_samples": 1,
        "val_samples": 1,
        "sampled_samples": 1,
        "pos_rate": 0.5,
    },
}
with open(model_path, "wb") as fh:
    pickle.dump(payload, fh)
with open(version_path, "w", encoding="utf-8") as fh:
    json.dump(
        {
            "model_version": payload["model_version"],
            "created_ts_ms": now_ms,
            "metrics": payload["metrics"],
            "path": model_path,
        },
        fh,
        separators=(",", ":"),
    )
print("stub_model_written=1")
PY
}

inject_watch() {
  local candidate_id="$1"
  local score="$2"
  local now_ms
  now_ms="$(python3 - <<'PY'
import time
print(int(time.time() * 1000))
PY
)"
  local expire_ms
  expire_ms="$((now_ms + 60000))"
  local payload
  payload="$(mktemp)"
  cat > "${payload}" <<EOF
{"schema_version":"1","event_type":"ARM_WATCH","candidate_id":"${candidate_id}","ts_utc_ms":${now_ms},"source":"smoke_signal_publish.sh","symbol":"BTCUSDT","direction":"LONG","confidence":0.95,"score":${score},"notional_usdt":120.0,"leverage":5,"entry":{"mode":"STOP_MARKET","trigger_price":50000.0,"max_entry_distance_pct":0.35,"expires_at_utc_ms":${expire_ms}},"exits":{"sl_pct":1.0,"tp_pct":2.0,"enable_tp":true,"enable_trailing":false,"trail_activate_pct":0.8,"trail_callback_rate":0.8,"working_type":"MARK_PRICE"},"ttl_sec":60,"trigger_price":50000.0,"filters_snapshot":{"funding_ok":true,"oi_ok":true,"arm_veto_reasons":[]},"features":{"score":${score},"spread_bps":1.5},"meta":{"smoke":true,"mode":"${candidate_id}"}}
EOF
  docker exec -i pump_hunter_redis redis-cli -x RPUSH "${WATCH_KEY}" < "${payload}" >/dev/null
  rm -f "${payload}"
}

run_phase() {
  local name="$1"
  local mode="$2"
  local score="$3"
  local expected_reason="$4"

  local override
  override="$(phase_override_file "${mode}")"
  trap 'rm -f "${override}"' RETURN

  echo "[smoke-signal] phase=${name} mode=${mode} starting services"
  docker compose -f docker-compose.yml -f "${override}" --env-file "${ENV_FILE}" \
    up -d --build --force-recreate redis ai_gatekeeper pump_hunter_producer

  sleep 20
  if [[ "${mode}" == "enforce" ]]; then
    ensure_stub_trained_model
    sleep 2
  fi
  local before
  before="$(signals_len)"
  local candidate_id
  candidate_id="smoke-signal-${mode}-$(date +%s)"
  echo "[smoke-signal] phase=${name} injecting candidate_id=${candidate_id} score=${score}"
  inject_watch "${candidate_id}" "${score}"

  sleep 20
  local after
  after="$(signals_len)"

  echo "[smoke-signal] phase=${name} len_before=${before} len_after=${after}"

  if ! docker compose logs --no-color ai_gatekeeper 2>&1 | grep -q "candidate_id=${candidate_id}"; then
    echo "[smoke-signal] FAIL: phase=${name} candidate log not found"
    exit 1
  fi

  if ! docker compose logs --no-color ai_gatekeeper 2>&1 | grep -q "reason=${expected_reason}.*candidate_id=${candidate_id}"; then
    echo "[smoke-signal] FAIL: phase=${name} expected reason=${expected_reason} not found"
    exit 1
  fi

  if ! docker compose logs --no-color ai_gatekeeper 2>&1 | grep -q "GK_PUB.*signal_id=${candidate_id}"; then
    echo "[smoke-signal] FAIL: phase=${name} expected GK_PUB for candidate ${candidate_id}"
    exit 1
  fi

  rm -f "${override}"
  trap - RETURN
}

run_phase "A" "fallback" "0.75" "model_not_ready_fallback"
run_phase "B" "enforce" "0.10" "prob_threshold_pass"

echo "[smoke-signal] PASS"
