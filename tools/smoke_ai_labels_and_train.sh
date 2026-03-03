#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ENV_FILE:-.env.pump_hunter_futures}"

cd "${ROOT_DIR}"

echo "[smoke-ai] starting services"
docker compose --env-file "${ENV_FILE}" up -d --build redis pump_hunter_producer ai_gatekeeper
sleep 10

echo "[smoke-ai] waiting for db_stats log line"
found_db_stats=0
for _ in $(seq 1 30); do
  if docker compose logs --no-color ai_gatekeeper 2>&1 | grep -q "\[ai_gatekeeper\] db_stats "; then
    found_db_stats=1
    break
  fi
  sleep 2
done
if [[ "${found_db_stats}" -ne 1 ]]; then
  echo "[smoke-ai] FAIL: db_stats log line not found"
  exit 1
fi

echo "[smoke-ai] validating labels composite PK"
pk_dump="$(docker compose exec -T ai_gatekeeper sqlite3 /app/state/pump_ai.sqlite 'PRAGMA table_info(labels);' || true)"
pk_candidate="$(echo "${pk_dump}" | awk -F'|' '$2=="candidate_id" {print $6}' | tail -n 1)"
pk_horizon="$(echo "${pk_dump}" | awk -F'|' '$2=="horizon_min" {print $6}' | tail -n 1)"
if [[ "${pk_candidate}" != "1" || "${pk_horizon}" != "2" ]]; then
  echo "[smoke-ai] FAIL: labels PK is not composite candidate_id(1), horizon_min(2)"
  echo "${pk_dump}"
  exit 1
fi

read_stats() {
  docker compose exec -T ai_gatekeeper python ai_store_diag.py --db /app/state/pump_ai.sqlite | tail -n 1
}

json_field() {
  local raw_json="$1"
  local field="$2"
  JSON_PAYLOAD="${raw_json}" python3 - "$field" <<'PY'
import json
import os
import sys
key = sys.argv[1]
payload = json.loads(os.environ.get("JSON_PAYLOAD", "{}") or "{}")
value = payload.get(key)
if value is None:
    print("")
else:
    print(value)
PY
}

json_query() {
  local raw_json="$1"
  local query="$2"
  JSON_PAYLOAD="${raw_json}" python3 - "$query" <<'PY'
import json
import os
import sys

payload = json.loads(os.environ.get("JSON_PAYLOAD", "{}") or "{}")
value = payload
for part in sys.argv[1].split("."):
    if not part:
        continue
    if isinstance(value, dict) and part in value:
        value = value[part]
    else:
        value = ""
        break
if value is None:
    print("")
else:
    print(value)
PY
}

before_stats="$(read_stats)"
before_schema_ok="$(json_field "${before_stats}" "SCHEMA_OK")"
if [[ "${before_schema_ok}" != "True" && "${before_schema_ok}" != "true" ]]; then
  echo "[smoke-ai] FAIL: ai_store_diag reports SCHEMA_OK=${before_schema_ok}"
  echo "${before_stats}"
  exit 1
fi
before_candidates="$(json_field "${before_stats}" "candidates_total")"
before_candidates="${before_candidates:-0}"
before_pending="$(json_field "${before_stats}" "pending_count")"
before_computed="$(json_field "${before_stats}" "computed_count")"
before_pos="$(json_field "${before_stats}" "pos_count")"
before_pending="${before_pending:-0}"
before_computed="${before_computed:-0}"
before_pos="${before_pos:-0}"

echo "[smoke-ai] injecting synthetic ARM_WATCH events"
docker compose exec -T pump_hunter_producer python3 - <<'PY'
import asyncio
import os
import time
import uuid
from redis_queue import RedisQueue
from signal_event import build_arm_watch_event

async def main() -> None:
    queue = RedisQueue(
        redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0"),
        queue_key=os.getenv("REDIS_WATCH_QUEUE_KEY", "pump_hunter:watch"),
    )
    await queue.connect_with_retry()
    now_ms = int(time.time() * 1000)
    for i in range(20):
        ts_ms = now_ms - (20 * 60_000) - (i * 45_000)
        trigger = 50000.0 + float(i)
        event = build_arm_watch_event(
            symbol="BTCUSDT",
            direction="LONG",
            confidence=0.82,
            score=0.82,
            notional_usdt=120.0,
            leverage=5,
            trigger_price=trigger,
            max_entry_distance_pct=0.35,
            expires_at_utc_ms=ts_ms + 60_000,
            sl_pct=1.0,
            tp_pct=2.0,
            enable_tp=True,
            enable_trailing=False,
            trail_activate_pct=0.8,
            trail_callback_rate=0.8,
            working_type="MARK_PRICE",
            ttl_sec=60,
            features={"score": 0.82, "spread_bps": 2.0, "recent_pump_pct": 0.3},
            meta={"smoke": "ai_labels_and_train", "nonce": str(uuid.uuid4())},
            ts_utc_ms=ts_ms,
        )
        await queue.publish(event.to_json())
    await queue.close()
    print("published=20")

asyncio.run(main())
PY

echo "[smoke-ai] waiting for label loop"
sleep 75

after_stats="$(read_stats)"
after_candidates="$(json_field "${after_stats}" "candidates_total")"
after_labeled="$(json_field "${after_stats}" "labeled_total")"
after_pos="$(json_field "${after_stats}" "pos_count")"
after_neg="$(json_field "${after_stats}" "neg_count")"
after_candidates="${after_candidates:-0}"
after_labeled="${after_labeled:-0}"
after_pos="${after_pos:-0}"
after_neg="${after_neg:-0}"
after_pending="$(json_field "${after_stats}" "pending_count")"
after_computed="$(json_field "${after_stats}" "computed_count")"
after_pending="${after_pending:-0}"
after_computed="${after_computed:-0}"

if [[ "${after_candidates}" -le "${before_candidates}" ]]; then
  echo "[smoke-ai] FAIL: candidates_total did not increase (before=${before_candidates}, after=${after_candidates})"
  exit 1
fi

if [[ "${after_labeled}" -gt 0 ]]; then
  if [[ $((after_pos + after_neg)) -eq 0 ]]; then
    echo "[smoke-ai] FAIL: labeled_total=${after_labeled} but pos_count+neg_count=0"
    exit 1
  fi
fi

echo "[smoke-ai] running pending-label backfill"
backfill_output="$(docker compose exec -T ai_gatekeeper python ai_store_diag.py --db /app/state/pump_ai.sqlite --backfill-labels --limit 5000 | tail -n 1)"
backfill_processed="$(json_query "${backfill_output}" "result.processed")"
backfill_pos="$(json_query "${backfill_output}" "result.positive")"
backfill_neg="$(json_query "${backfill_output}" "result.negative")"
echo "[smoke-ai] backfill processed=${backfill_processed:-0} positive=${backfill_pos:-0} negative=${backfill_neg:-0}"

post_backfill_stats="$(read_stats)"
post_pending="$(json_field "${post_backfill_stats}" "pending_count")"
post_computed="$(json_field "${post_backfill_stats}" "computed_count")"
post_pos="$(json_field "${post_backfill_stats}" "pos_count")"
post_pending="${post_pending:-0}"
post_computed="${post_computed:-0}"
post_pos="${post_pos:-0}"

if [[ "${post_computed}" -le "${before_computed}" && "${post_pending}" -ge "${before_pending}" ]]; then
  echo "[smoke-ai] FAIL: pending/computed did not improve (before pending=${before_pending}, computed=${before_computed}; after pending=${post_pending}, computed=${post_computed})"
  exit 1
fi

if [[ "${post_pos}" -lt 10 ]]; then
  echo "[smoke-ai] FAIL: pos_count=${post_pos} (<10). Tune LABEL_POS_UP_PCT/LABEL_NEG_UP_PCT/LABEL_MAX_DD_PCT and rerun."
  exit 1
fi

echo "[smoke-ai] validating single_class guard does not overwrite model"
guard_output="$(docker compose exec -T ai_gatekeeper python3 - <<'PY'
import asyncio
import os
import tempfile
from ai_gatekeeper import AIGatekeeperService
from ai_store import PumpAIStore
from config import load_ai_gatekeeper_config

tmp_db = tempfile.NamedTemporaryFile(prefix="ai-single-class-", suffix=".sqlite", delete=False)
tmp_db_path = tmp_db.name
tmp_db.close()
tmp_model_dir = tempfile.mkdtemp(prefix="ai-single-class-model-")
tmp_model_path = os.path.join(tmp_model_dir, "current", "model.pkl")
tmp_version_path = os.path.join(tmp_model_dir, "current", "version.json")
os.makedirs(os.path.dirname(tmp_model_path), exist_ok=True)
with open(tmp_model_path, "wb") as fh:
    fh.write(b"baseline")
baseline_size = os.path.getsize(tmp_model_path)

store = PumpAIStore(tmp_db_path)
for i in range(210):
    cid = f"single-{i}"
    store.upsert_candidate(
        candidate_id=cid,
        ts_ms=1700000000000 + i * 60000,
        symbol="BTCUSDT",
        direction="LONG",
        score=0.8,
        features={"score": 0.8},
        trigger_price=50000.0,
        horizon_min=10,
        target_pct=3.0,
        max_dd_pct=1.0,
        raw_json="{}",
    )
    store.upsert_label(
        candidate_id=cid,
        label=0,
        reason="fail",
        entry_ref_price=50000.0,
        max_up_pct=0.2,
        max_dd_pct=-1.5,
        horizon_min=10,
    )
store.close()

os.environ["AI_DATA_PATH"] = tmp_db_path
os.environ["AI_MODEL_PATH"] = tmp_model_path
os.environ["AI_MODEL_VERSION_PATH"] = tmp_version_path
os.environ["MIN_SAMPLES_FOR_TRAIN"] = "200"
cfg = load_ai_gatekeeper_config()
svc = AIGatekeeperService(cfg)
trained = asyncio.run(svc.train_once(reason="single_class_smoke"))
asyncio.run(svc.close())

size_after = os.path.getsize(tmp_model_path)
print(f"trained={trained} baseline_size={baseline_size} size_after={size_after}")
PY
)"
echo "${guard_output}"
if ! echo "${guard_output}" | grep -q "trained=False"; then
  echo "[smoke-ai] FAIL: single_class guard did not skip training"
  exit 1
fi

if ! docker compose exec -T ai_gatekeeper sh -lc 'test -s /app/models/current/model.pkl'; then
  echo "[smoke-ai] FAIL: /app/models/current/model.pkl is missing"
  exit 1
fi

echo "[smoke-ai] PASS"
