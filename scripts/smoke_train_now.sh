#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[smoke_train_now] ensuring services"
docker compose up -d redis
docker compose up -d --force-recreate ai_gatekeeper

echo "[smoke_train_now] seeding labeled rows for deterministic train"
docker compose exec -T ai_gatekeeper python - <<'PY'
import time

from ai_store import PumpAIStore

db = "/tmp/pump_ai_smoke.sqlite"
store = PumpAIStore(db)
try:
    horizon = 10
    base_ts = int(time.time() * 1000) - 3_600_000
    for i in range(80):
        cid = f"smoke-train-now-{i:04d}"
        ts_ms = base_ts + i * 1_000
        feat = {
            "score": 0.9 if i % 7 == 0 else 0.4,
            "trigger_price": 100.0 + i,
            "direction_is_long": 1.0,
            "symbol_bucket": float(i % 11),
            "vol_ratio_watch": 2.2 if i % 7 == 0 else 1.1,
            "vol_ratio_entry": 2.8 if i % 7 == 0 else 1.2,
        }
        store.upsert_candidate(
            candidate_id=cid,
            ts_ms=ts_ms,
            symbol="BTCUSDT",
            direction="LONG",
            score=feat["score"],
            features=feat,
            trigger_price=feat["trigger_price"],
            horizon_min=horizon,
            target_pct=3.0,
            max_dd_pct=1.0,
            raw_json="{}",
        )
        is_pos = 1 if i % 7 == 0 else 0
        store.upsert_label(
            candidate_id=cid,
            label=is_pos,
            reason="success" if is_pos else "fail",
            entry_ref_price=feat["trigger_price"],
            max_up_pct=1.5 if is_pos else 0.2,
            max_dd_pct=-0.2 if is_pos else -1.4,
            horizon_min=horizon,
        )
finally:
    store.close()

print("seed_ok", True)
PY

echo "[smoke_train_now] running one-shot train_now"
set +e
train_out="$(docker compose exec -T ai_gatekeeper \
  env AI_DATA_PATH=/tmp/pump_ai_smoke.sqlite \
      AI_MODEL_PATH=/tmp/models/current/model.pkl \
      AI_MODEL_VERSION_PATH=/tmp/models/current/version.json \
      AI_BOOTSTRAP_MODE=1 AI_MIN_POS_SAMPLES_BOOTSTRAP=5 MIN_SAMPLES_FOR_TRAIN=20 \
  python -m ai_gatekeeper train_now --backfill 500 --min-samples 50 --min-pos 5 --force 2>&1)"
status=$?
set -e
printf '%s\n' "$train_out"

if [ "$status" -ne 0 ]; then
  echo "[smoke_train_now] FAIL: expected exit=0 got $status"
  exit 1
fi

if ! printf '%s\n' "$train_out" | grep -q "saved model"; then
  echo "[smoke_train_now] FAIL: expected 'saved model' output"
  exit 1
fi

if ! printf '%s\n' "$train_out" | grep -q "type=lightgbm"; then
  echo "[smoke_train_now] FAIL: expected type=lightgbm in output"
  exit 1
fi

if printf '%s\n' "$train_out" | grep -q "No module named 'lightgbm'"; then
  echo "[smoke_train_now] FAIL: found lightgbm import error"
  exit 1
fi

echo "[smoke_train_now] PASS"
