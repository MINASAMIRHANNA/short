# QA Report — OMS GTD + AI Gatekeeper Patch

Date: 2026-02-25 (UTC)

## 0) 2026-02-28 GTD epoch startup crash hotfix validation

### 0.1 Static compile
Command:
```bash
python3 -m compileall oms/nautilus_runtime_patch.py oms/strategy.py scripts/smoke_oms_reconcile_gtd_epoch_hotfix.sh
```
Observed: `PASS`.

### 0.2 `nautilus_oms` image rebuild
Command:
```bash
DOCKER_HOST=unix:///home/mina/.docker/desktop/docker.sock docker compose build nautilus_oms
```
Observed: `Image pump-nautilus_oms Built`.

### 0.3 New smoke: GTD epoch reconcile guard + `-2011` idempotent cancel
Command:
```bash
DOCKER_HOST=unix:///home/mina/.docker/desktop/docker.sock ./scripts/smoke_oms_reconcile_gtd_epoch_hotfix.sh
```
Observed highlights:
```text
[OMS] runtime patch applied target=OrderStatusReport.__init__
LOG [OMS] GTD epoch sanitizer applied source=smoke ... time_in_force=GTD ... fallback_tif=GTC
LOG [OMS] GTD epoch sanitizer applied source=ExecutionEngine.reconcile_execution_report.pre ... fallback_tif=GTC
LOG cancel standard idempotent already_gone ...
LOG cancel algo idempotent already_gone ...
gtd_guard_ok True
cancel_idempotent_ok True
[smoke_oms_reconcile_gtd_epoch_hotfix] PASS
```
Assessment: **PASS** (sanitizer active, no crash path, cancel idempotency confirmed).

## 0) 2026-02-27 OMS algo/conditional stability patch validation

### 0.1 Static compile
Command:
```bash
python3 -m compileall .
```
Observed: `PASS` (including `oms/main.py`, `oms/strategy.py`, `oms/nautilus_runtime_patch.py`, `nautilus_executor_worker.py`).

### 0.2 `nautilus_oms` image build
Command:
```bash
DOCKER_HOST=unix:///home/mina/.docker/desktop/docker.sock docker compose build nautilus_oms
```
Observed output (tail):
```text
...
#14 naming to docker.io/library/pump-nautilus_oms:latest done
#14 DONE 0.9s
Image pump-nautilus_oms Built
```
Assessment: **PASS**

### 0.3 New smoke: standard+algo reconcile cancel idempotency (`-2011`)
Command:
```bash
DOCKER_HOST=unix:///home/mina/.docker/desktop/docker.sock bash scripts/smoke_binance_algo_reconcile.sh
```
Observed highlights:
```text
LOG cancel standard idempotent already_gone ...
LOG cancel algo idempotent already_gone ...
LOG reconcile orphan canceled kind=standard ...
LOG reconcile orphan canceled kind=algo ...
smoke_ok True
[smoke_binance_algo_reconcile] PASS
```
Assessment: **PASS**

### 0.4 Existing smoke rerun: exit-state idempotency across restart-equivalent run
Command:
```bash
DOCKER_HOST=unix:///home/mina/.docker/desktop/docker.sock bash scripts/smoke_oms_exit_idempotency.sh
```
Observed highlights:
```text
scenario_ok True
first_call {'missing': 2, 'repaired': 0, ...}
second_call {'missing': 0, 'repaired': 0, ...}
after_restart_call {'missing': 0, 'repaired': 0, ...}
exit_state {'sl_status': 'assumed_existing', 'tr_status': 'assumed_existing', 'attempts': 2}
[smoke_oms_exit_idempotency] PASS
```
Assessment: **PASS**

### 0.5 Env audit consistency
Commands:
```bash
python scripts/env_audit.py --compose docker-compose.yml --out docs/env
bash scripts/env_validate.sh
```
Observed summary:
```text
required=4 optional=175 secrets=4 missing=0 unused=0 conflicts=0
```
Assessment: **PASS**

## 0) SQLite labels schema v2 (horizon-aware) validation

### 0.1 Legacy-before sample (candidate_id-only PK)
Command:
```bash
python3 - <<'PY'
import sqlite3, tempfile
legacy = tempfile.NamedTemporaryFile(suffix='.sqlite', delete=False)
path = legacy.name
legacy.close()
conn = sqlite3.connect(path)
conn.execute("CREATE TABLE labels (candidate_id TEXT PRIMARY KEY, strong_pump INTEGER, computed_ts_ms INTEGER)")
conn.commit()
print(conn.execute("PRAGMA table_info(labels)").fetchall())
conn.close()
PY
```
Observed output:
```text
[(0, 'candidate_id', 'TEXT', 0, None, 1), (1, 'strong_pump', 'INTEGER', 0, None, 0), (2, 'computed_ts_ms', 'INTEGER', 0, None, 0)]
```

### 0.2 In-container schema after migration
Command:
```bash
docker compose exec -T ai_gatekeeper sqlite3 /app/state/pump_ai.sqlite "PRAGMA table_info(labels);"
```
Observed output:
```text
0|candidate_id|TEXT|1||1
1|horizon_min|INTEGER|1||2
2|mfe_pct|REAL|0||0
3|mae_pct|REAL|0||0
4|strong_pump|INTEGER|0||0
5|computed_ts_ms|INTEGER|1||0
6|label|INTEGER|0||0
7|reason|TEXT|0||0
8|entry_ref_price|REAL|0||0
9|max_up_pct|REAL|0||0
10|max_dd_pct|REAL|0||0
11|labeled_ts_utc|TEXT|0||0
```
Assessment: **PASS** (`candidate_id` pk=1, `horizon_min` pk=2).

### 0.3 In-container diagnostics (schema + per-horizon counts)
Command:
```bash
docker compose exec -T ai_gatekeeper python ai_store_diag.py --db /app/state/pump_ai.sqlite
```
Observed highlights:
```json
{
  "SCHEMA_OK": true,
  "labels_pk_columns": ["candidate_id","horizon_min"],
  "labels_by_horizon": [{"horizon_min":10,"count":44}],
  "schema_mismatch": "ok"
}
```
Assessment: **PASS**

### 0.4 Two-horizon coexistence + manual-label preserve
Command:
```bash
python3 - <<'PY'
import os, sqlite3, tempfile
from ai_store import PumpAIStore

tmp = tempfile.NamedTemporaryFile(suffix='.sqlite', delete=False); path = tmp.name; tmp.close()
conn = sqlite3.connect(path)
conn.execute("CREATE TABLE labels (candidate_id TEXT PRIMARY KEY, strong_pump INTEGER, computed_ts_ms INTEGER, label INTEGER, reason TEXT)")
conn.execute("INSERT INTO labels(candidate_id,strong_pump,computed_ts_ms,label,reason) VALUES ('legacy',1,1700000000000,NULL,'legacy_row')")
conn.commit(); conn.close()

os.environ['AI_PUMP_HORIZON_MIN'] = '13'
store = PumpAIStore(path)
store.upsert_label(candidate_id='legacy', label=0, reason='new_horizon', entry_ref_price=50000.0, max_up_pct=0.2, max_dd_pct=-1.2, horizon_min=21)
n = store.conn.execute("SELECT COUNT(1) FROM labels WHERE candidate_id='legacy'").fetchone()[0]
store.upsert_label(candidate_id='manual', label=1, reason='manual_override', entry_ref_price=50000.0, max_up_pct=3.0, max_dd_pct=-0.5, horizon_min=10)
store.upsert_label(candidate_id='manual', label=None, reason=None, entry_ref_price=50010.0, max_up_pct=2.0, max_dd_pct=-0.6, horizon_min=10)
manual = store.conn.execute("SELECT label,strong_pump,reason FROM labels WHERE candidate_id='manual' AND horizon_min=10").fetchone()
print("count_legacy=", n, "manual_after=", tuple(manual))
store.close()
PY
```
Observed output:
```text
count_legacy= 2 manual_after= (1, 1, 'manual_override')
```
Assessment: **PASS**

## 1) Static compile
Command:
```bash
python3 -m compileall .
```
Result: **PASS**

## 1.1 Pytest
Command:
```bash
python3 -m pytest -q
```
Observed output:
```text
No module named pytest
```
Assessment: **BLOCKED IN THIS ENVIRONMENT** (pytest is not installed and external package install is unavailable due network restriction).

## 2) GTD clamp evidence (`-5040` prevention logic)
Command:
```bash
python3 - <<'PY'
from datetime import datetime, timezone
from oms.gtd_utils import compute_gtd_expiry_plan
now = datetime(2026, 2, 25, 12, 0, 0, 250000, tzinfo=timezone.utc)
plan = compute_gtd_expiry_plan(now_utc=now, ttl_sec=60, gtd_min_ahead_sec=610)
print('delta_sec=', round(plan.delta_sec,3), 'effective=', plan.effective_expiry_utc.isoformat(), 'min_required=', plan.min_required_expiry_utc.isoformat())
PY
```
Observed output:
```text
delta_sec= 610.75 effective= 2026-02-25T12:10:11+00:00 min_required= 2026-02-25T12:10:11+00:00
```
Assessment: **PASS** (delta is safely above 600 seconds).

## 3) DB diagnostics evidence (`ai_store_diag.py`)
Command:
```bash
python3 ai_store_diag.py --db /tmp/pump_ai_missing.sqlite
```
Observed output:
```json
{"ambiguous_count":0,"candidates_total":0,"db_exists":false,"db_path":"/tmp/pump_ai_missing.sqlite","labeled_total":0,"last_candidate_ts":null,"last_candidate_ts_ms":null,"last_label_ts":null,"last_label_ts_ms":null,"neg_count":0,"pos_count":0,"tables":[]}
```
Assessment: **PASS** (module works without sqlite CLI and returns structured stats).

## 4) Training guard evidence (`single_class` skip + no overwrite)
Command:
```bash
python3 - <<'PY'
import asyncio
import os
import sys
import tempfile
import types

redis_pkg = types.ModuleType("redis")
redis_async = types.ModuleType("redis.asyncio")
class _DummyClient:
    async def ping(self): return True
    async def aclose(self): return None
def _from_url(*args, **kwargs): return _DummyClient()
redis_async.from_url = _from_url
redis_pkg.asyncio = redis_async
sys.modules["redis"] = redis_pkg
sys.modules["redis.asyncio"] = redis_async

from ai_gatekeeper import AIGatekeeperService
from ai_store import PumpAIStore
from config import load_ai_gatekeeper_config

tmp_db = tempfile.NamedTemporaryFile(prefix="ai-single-class-", suffix=".sqlite", delete=False)
tmp_db_path = tmp_db.name
tmp_db.close()
store = PumpAIStore(tmp_db_path)
for i in range(210):
    cid = f"single-{i}"
    store.upsert_candidate(candidate_id=cid, ts_ms=1700000000000 + i * 60000, symbol="BTCUSDT", direction="LONG", score=0.8, features={"score": 0.8}, trigger_price=50000.0, horizon_min=10, target_pct=3.0, max_dd_pct=1.0, raw_json="{}")
    store.upsert_label(candidate_id=cid, label=0, reason="fail", entry_ref_price=50000.0, max_up_pct=0.2, max_dd_pct=-1.2, horizon_min=10)
store.close()

model_root = tempfile.mkdtemp(prefix="ai-model-")
model_path = os.path.join(model_root, "current", "model.pkl")
version_path = os.path.join(model_root, "current", "version.json")
os.makedirs(os.path.dirname(model_path), exist_ok=True)
with open(model_path, "wb") as fh:
    fh.write(b"baseline")
size_before = os.path.getsize(model_path)

os.environ["AI_DATA_PATH"] = tmp_db_path
os.environ["AI_MODEL_PATH"] = model_path
os.environ["AI_MODEL_VERSION_PATH"] = version_path
os.environ["AI_MIN_TRAIN_SAMPLES"] = "200"

cfg = load_ai_gatekeeper_config()
svc = AIGatekeeperService(cfg)
trained = asyncio.run(svc.train_once(reason="single_class_guard_check"))
size_after = os.path.getsize(model_path)
print(f"trained={trained} size_before={size_before} size_after={size_after}")
asyncio.run(svc.close())
PY
```
Observed output:
```text
[ai_gatekeeper] train skipped reason=single_class_guard_check single_class classes=[0] samples=210 positives=0
trained=False size_before=8 size_after=8
```
Assessment: **PASS** (single-class skip works; current model file unchanged).

## 5) Successful training evidence (when classes/positives are sufficient)
Command:
```bash
python3 - <<'PY'
import asyncio
import os
import sys
import tempfile
import types

redis_pkg = types.ModuleType("redis")
redis_async = types.ModuleType("redis.asyncio")
class _DummyClient:
    async def ping(self): return True
    async def aclose(self): return None
def _from_url(*args, **kwargs): return _DummyClient()
redis_async.from_url = _from_url
redis_pkg.asyncio = redis_async
sys.modules["redis"] = redis_pkg
sys.modules["redis.asyncio"] = redis_async

from ai_gatekeeper import AIGatekeeperService
from ai_store import PumpAIStore
from config import load_ai_gatekeeper_config

tmp_db = tempfile.NamedTemporaryFile(prefix="ai-train-", suffix=".sqlite", delete=False)
tmp_db_path = tmp_db.name
tmp_db.close()
store = PumpAIStore(tmp_db_path)
for i in range(260):
    label = 1 if i % 4 == 0 else 0
    cid = f"mix-{i}"
    store.upsert_candidate(candidate_id=cid, ts_ms=1700000000000 + i * 60000, symbol="BTCUSDT", direction="LONG", score=0.5 + (0.4 if label == 1 else 0.0), features={"score": 0.5 + (0.4 if label == 1 else 0.0), "spread_bps": 2.0 + i % 3}, trigger_price=50000.0 + i, horizon_min=10, target_pct=3.0, max_dd_pct=1.0, raw_json="{}")
    store.upsert_label(candidate_id=cid, label=label, reason="success" if label == 1 else "fail", entry_ref_price=50000.0, max_up_pct=3.5 if label == 1 else 0.3, max_dd_pct=-0.6 if label == 1 else -1.4, horizon_min=10)
store.close()

model_root = tempfile.mkdtemp(prefix="ai-model-")
model_path = os.path.join(model_root, "current", "model.pkl")
version_path = os.path.join(model_root, "current", "version.json")
os.environ["AI_DATA_PATH"] = tmp_db_path
os.environ["AI_MODEL_PATH"] = model_path
os.environ["AI_MODEL_VERSION_PATH"] = version_path
os.environ["AI_MIN_TRAIN_SAMPLES"] = "200"
os.environ["AI_MIN_POS_SAMPLES"] = "10"
cfg = load_ai_gatekeeper_config()
svc = AIGatekeeperService(cfg)
trained = asyncio.run(svc.train_once(reason="train_guard_success_check"))
print("trained=", trained)
print("model_exists=", os.path.exists(model_path))
print("model_info_exists=", os.path.exists(os.path.join(os.path.dirname(model_path), "model_info.json")))
asyncio.run(svc.close())
PY
```
Observed output:
```text
[ai_gatekeeper] lightgbm unavailable; using logistic_regression
[ai_gatekeeper] model trained reason=train_guard_success_check version=... type=numpy_logistic_regression metrics={...}
trained= True
model_exists= True
model_info_exists= True
```
Assessment: **PASS** (training succeeds when data quality is sufficient; metadata file is generated).

## 6) Docker compose build/start
Command:
```bash
docker compose --env-file .env.pump_hunter_futures build nautilus_oms ai_gatekeeper
```
Observed output:
```text
failed to connect to the docker API at unix:///Users/minasamir/.docker/run/docker.sock
```
Assessment: **BLOCKED IN THIS ENVIRONMENT** (Docker daemon unavailable in current runner).

## 7) Smoke script syntax checks
Commands:
```bash
bash -n tools/smoke_gtd_no_5040.sh
bash -n tools/smoke_ai_labels_and_train.sh
```
Result: **PASS**

## 8) AI backfill + threshold alignment validation

### 8.1 Static compile
Command:
```bash
python3 -m compileall ai_gatekeeper.py ai_store.py ai_model.py ai_store_diag.py config.py
```
Result: **PASS**

### 8.2 Diagnostics command (new counts)
Command:
```bash
python3 ai_store_diag.py --db /tmp/nonexistent_pump_ai.sqlite
```
Observed output includes new fields:
```json
{
  "pending_count": 0,
  "computed_count": 0,
  "ambiguous_count": 0,
  "insufficient_bars_count": 0
}
```
Assessment: **PASS**

### 8.3 Backfill CLI smoke (new command path)
Command:
```bash
python3 ai_store_diag.py --db /tmp/nonexistent_pump_ai.sqlite --backfill-labels --limit 10
```
Observed output includes:
```json
{
  "action": "backfill_labels",
  "result": {
    "processed": 0,
    "selected_pending_rows": 0,
    "label_pos_up_pct": 1.2,
    "label_neg_up_pct": 0.4,
    "label_max_dd_pct": 0.8
  },
  "stats": {
    "SCHEMA_OK": true,
    "labels_pk_columns": ["candidate_id", "horizon_min"]
  }
}
```
Assessment: **PASS**

### 8.4 Shell smoke scripts syntax
Commands:
```bash
bash -n tools/smoke_ai_labels_and_train.sh
bash -n tools/smoke_watch_inject.sh
bash -n smoke_watch_inject.sh
```
Result: **PASS**

### 8.5 Runtime smoke commands to run in Docker stack
Commands:
```bash
docker compose exec -T ai_gatekeeper python ai_store_diag.py --db /app/state/pump_ai.sqlite

docker compose exec -T ai_gatekeeper python ai_store_diag.py --db /app/state/pump_ai.sqlite --backfill-labels --limit 5000

tools/smoke_ai_labels_and_train.sh

tools/smoke_watch_inject.sh
```
Expected evidence:
- `pending_count` decreases or `computed_count` increases after backfill.
- `pos_count` grows (target `>= 10` for smoke quality gate).
- Gatekeeper logs include `[GK_PUB]` for injected watch with `GK_FORCE_PROB=0.99`.
- `pump_hunter:signals` list length increases in smoke inject flow.

### 8.6 Runtime smoke execution (completed)
Commands run:
```bash
./tools/smoke_watch_inject.sh
/Users/minasamir/Desktop/Pump/tools/smoke_ai_labels_and_train.sh
```
Observed excerpts:
```text
[smoke-inject] signals type=list len_before=4 len_after=5
[smoke-inject] PASS
```
```text
[smoke-ai] backfill processed=0 positive=0 negative=0
[smoke-ai] PASS
```
Assessment: **PASS**

### 8.7 Live db evidence after patch
Command:
```bash
docker compose exec -T ai_gatekeeper python ai_store_diag.py --db /app/state/pump_ai.sqlite
```
Observed highlights:
```json
{
  "SCHEMA_OK": true,
  "pending_count": 0,
  "computed_count": 87,
  "pos_count": 82,
  "neg_count": 1,
  "labels_pk_columns": ["candidate_id", "horizon_min"]
}
```

Command:
```bash
docker compose exec -T ai_gatekeeper python ai_store_diag.py --db /app/state/pump_ai.sqlite --backfill-labels --limit 5000
```
Observed highlights:
```json
{
  "action": "backfill_labels",
  "result": {
    "selected_pending_rows": 0,
    "processed": 0,
    "positive": 0,
    "negative": 0,
    "ambiguous": 0,
    "insufficient_bars": 0
  }
}
```
Assessment: **PASS** (no pending rows left; backfill path operational).

## 9) WATCH->SIGNAL publish fix validation

### 9.1 Compile
Command:
```bash
python3 -m compileall .
```
Result: **PASS**

### 9.2 Deterministic smoke for SIGNAL publish (new)
Command:
```bash
./tools/smoke_signal_publish.sh
```
Observed:
```text
[smoke-signal] phase=A ... PASS path via fallback_not_ready
[smoke-signal] phase=B ... PASS path via enforce_ready
[smoke-signal] PASS
```
Assessment: **PASS**

### 9.3 Fallback-mode proof (readiness OFF, fallback ON)
Command:
```bash
# override env: GK_ENFORCE_MIN_POS=9999, GK_ENFORCE_MIN_SAMPLES=9999, GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY=1
# inject watch candidate score=0.75
```
Observed log evidence:
```text
[GK_DECISION] ... score=0.750 watch_threshold=0.700 prob=0.7500 prob_threshold=0.700 model_ready=False enforce=False ... decision=ARM reason=model_not_ready_fallback candidate_id=smoke-fallback-proof-1772111927
[GK_PUB] mode=fallback_not_ready ... signal_id=smoke-fallback-proof-1772111927 ...
```
Assessment: **PASS**

### 9.4 Enforce-mode proof (readiness ON + forced prob)
Command:
```bash
# smoke phase B override: GK_ENFORCE_MIN_POS=1, GK_ENFORCE_MIN_SAMPLES=1, GK_FORCE_PROB=0.99, GK_PROB_THRESHOLD=0.70
```
Observed log evidence:
```text
[GK_DECISION] ... score=0.100 watch_threshold=0.700 prob=0.9900 prob_threshold=0.700 model_ready=True enforce=True ... decision=ARM reason=prob_threshold_pass candidate_id=smoke-signal-enforce-1772111846
[GK_PUB] mode=enforce_ready ... signal_id=smoke-signal-enforce-1772111846 ... pump_prob=0.9900
```
Assessment: **PASS**

### 9.5 Effective threshold startup line
Observed log evidence:
```text
[ai_gatekeeper] thresholds GK_WATCH_SCORE_THRESHOLD=0.700 GK_PROB_THRESHOLD=0.700 GK_ENFORCE_MIN_POS=1 GK_ENFORCE_MIN_SAMPLES=1 ...
```
Assessment: **PASS**
