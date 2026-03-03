# Patch Notes — OMS GTD Hardening + AI Gatekeeper Reliability

## Update: OMS startup crash hotfix for invalid GTD epoch during reconcile

### Critical fix
- Added additive runtime sanitizer in `/home/mina/projects/pump/oms/nautilus_runtime_patch.py` for malformed GTD order reports which could crash OMS at startup with:
  - `ValueError: expire_time_ns cannot be <= UNIX epoch`.
- The patch now normalizes invalid `GTD` reports to `GTC` when `expire_time` is missing/invalid (`<= epoch`) at two boundaries:
  - Binance futures report mapping (`BinanceFuturesOrderData.parse_to_order_status_report`)
  - Binance futures algo report mapping (`BinanceFuturesAlgoOrderData._parse_to_order_status_report`)
  - `OrderStatusReport.__init__` defensive fallback (global guard for this process).
- Behavior is additive and safe:
  - bad report is sanitized/logged, single bad event is tolerated, OMS stays alive.

### Additional hardening retained
- `-2011/-2013` cancel errors treated as idempotent success for standard and algo cancel paths.
- Reconcile includes standard + algo open orders and orphan cleanup.
- Trailing-stop submission in OMS strategy no longer sends `trigger_price` for trailing; uses activation/callback semantics.
- ALGO_UPDATE `_mem` compatibility patch remains active.
- Instrument-cache miss handling remains non-fatal with warning + event drop.

## Update: OMS exit attachment/repair idempotency (duplicate ClientOrderId fix)

### What changed
- Added persistent exit state in `/home/mina/projects/pump/oms/strategy.py` using Redis keys:
  - `phf:exit_state:<signal_id>`
  - TTL controlled by `OMS_EXIT_STATE_TTL_SEC` (default `604800` seconds / 7 days).
- Exit state now tracks deterministic IDs and statuses (`sl_status`, `tr_status`, optional `tp_status`) plus `attempts` and `last_attempt_ts`.
- Attach/repair logic now treats these statuses as authoritative:
  - skips resubmission when status is `submitted`, `open`, `assumed_existing`, or `filled`.
  - marks duplicate-id failures as `assumed_existing` and suppresses repeat retries.
  - logs: `[OMS] exit duplicate assumed existing signal_id=... client_order_id=...`.
- Repair loop now applies per-signal backoff (`OMS_EXIT_REPAIR_MIN_INTERVAL_SEC`, default `30`) to prevent per-cycle retry spam.
- Missing detection now uses both:
  - Binance REST open orders
  - Nautilus cache open orders (best-effort), plus persisted exit-state status.
- `placed=[...]` logging now only includes submit calls that did not throw.
- Added unified standard/algo cancel helpers in OMS strategy:
  - standard: `cancel_order` path
  - algo: `cancel_algo_order` path
  - Binance `-2011/-2013` treated as idempotent success (already gone).
- Reconcile now merges standard + algo open orders into one effective set and cancels stale orphaned `phf-*` orders with no open position.

### Exec engine visibility toggles
- Added env wiring in `/home/mina/projects/pump/oms/config.py` and `/home/mina/projects/pump/oms/main.py`:
  - `OMS_SNAPSHOT_ORDERS` -> `LiveExecEngineConfig.snapshot_orders`
  - `OMS_OPEN_CHECK_INTERVAL_SEC` -> `LiveExecEngineConfig.open_check_interval_secs`

### Trailing stop and algo robustness
- Trailing exit submission path now normalizes/validates:
  - `callback_rate` clamped to Binance-safe range (`0.1..10.0`)
  - activation price derived with epsilon vs reference price to avoid immediate trigger
  - prefers mark-price trigger context and includes activation-style params
  - logs actionable hint on `INVALID_TRIGGER_PRICE`.
- Legacy worker (`nautilus_executor_worker.py`) now treats cancel `-2011/-2013` as idempotent success and adds trailing param diagnostics.

### ALGO_UPDATE crash hardening
- Added runtime startup patch module:
  - `/home/mina/projects/pump/oms/nautilus_runtime_patch.py`
- Patch targets Nautilus futures user schema algo-finish handler to avoid direct `_mem` access assumptions and safely recover quantity conversion.
- Any unexpected ALGO update parse mismatch is logged and the single event is dropped without crashing OMS.

### Smoke evidence
- Added `/home/mina/projects/pump/scripts/smoke_oms_exit_idempotency.sh`.
- Smoke simulates duplicate `ClientOrderId` exit submissions, then a restart-equivalent reattach path.
- Expected result:
  - first pass records duplicate-assumed-existing once per exit ID.
  - subsequent passes (including restart-equivalent) do not resubmit and report `missing=0 repaired=0`.

## Update: SQLite labels horizon-aware schema migration

### What changed
- Reworked `/Users/minasamir/Desktop/Pump/ai_store.py` labels schema to be horizon-aware:
  - `PRIMARY KEY(candidate_id, horizon_min)`
  - supports multiple horizons per candidate without overwrites.
- Added SQLite hardening in store initialization:
  - `sqlite3.connect(..., timeout=30, check_same_thread=False)`
  - `PRAGMA journal_mode=WAL`
  - `PRAGMA synchronous=NORMAL`
  - `PRAGMA busy_timeout=5000`
  - `PRAGMA foreign_keys=ON`
- Implemented auto-migration for existing `labels` tables:
  - detects schema mismatch/missing columns/wrong PK
  - migrates data into new `labels_new`
  - uses default `horizon_min` from `AI_PUMP_HORIZON_MIN` (or `0`) when missing
  - resolves duplicates by keeping newest `computed_ts_ms`
  - swaps tables safely inside transaction.
- Updated label upsert conflict target:
  - `ON CONFLICT(candidate_id, horizon_min)`
  - preserves manual override values with `COALESCE(excluded.label, labels.label)` and similar for `reason`, `labeled_ts_utc`.
- Updated horizon-specific queries:
  - `unlabeled_candidates_older_than(..., horizon_min=...)`
  - `training_rows(..., horizon_min=...)`
  - `count_labels_since(..., horizon_min=...)`
  - training target remains `COALESCE(label, strong_pump)`.
- Wired ai gatekeeper to pass horizon into store queries:
  - `/Users/minasamir/Desktop/Pump/ai_gatekeeper.py`
- Extended diagnostics:
  - `/Users/minasamir/Desktop/Pump/ai_store_diag.py`
  - now reports PK order, schema status (`SCHEMA_OK`), per-horizon label counts, and sample label rows.
- Added migration regression tests:
  - `/Users/minasamir/Desktop/Pump/tests/test_ai_store_schema_migration.py`
- Strengthened smoke check:
  - `/Users/minasamir/Desktop/Pump/tools/smoke_ai_labels_and_train.sh` now asserts composite PK.

## Scope
This patch is additive and keeps existing producer/executor behavior intact while hardening OMS GTD handling and improving AI gatekeeper training quality/reliability.

## OMS (`nautilus_oms`)

### GTD / `-5040` hardening
- Added pure GTD expiry utility: `/Users/minasamir/Desktop/Pump/oms/gtd_utils.py`
  - `compute_gtd_expiry_plan(...)`
  - Rounds to next whole second.
  - Enforces `expiry >= now + max(gtd_min_ahead_sec, 605)`.
  - Applies final clamp if computed delta is below 600s.
- Wired GTD utility into order-build path:
  - `/Users/minasamir/Desktop/Pump/oms/strategy.py`
  - GTD plan is computed once per entry submit.
  - Warns if desired GTD delta is below Binance minimum.
  - Adds per-order GTD submit log with:
    - `client_order_id`, `now_utc`, `expiry_utc`, `delta_sec`, `trigger_price`, `trigger_type`.
- `OMS_GTD_MIN_AHEAD_SEC` parsing floor tightened:
  - `/Users/minasamir/Desktop/Pump/oms/config.py`
  - now `max(605, env)`

### Cancel idempotency (`-2011`)
- Existing unknown-order handling remains in place and is used in expiry cancel flow:
  - `/Users/minasamir/Desktop/Pump/oms/strategy.py`
  - `-2011/-2013` treated as already gone (non-fatal), no noisy retries.

## AI Gatekeeper

### DB diagnostics (no sqlite CLI dependency)
- Added diagnostics module:
  - `/Users/minasamir/Desktop/Pump/ai_store_diag.py`
  - `get_db_stats(db_path)` returns:
    - tables, candidates_total, labeled_total, pos/neg/ambiguous counts, last candidate/label timestamps.
- Integrated diagnostics logging into gatekeeper:
  - `/Users/minasamir/Desktop/Pump/ai_gatekeeper.py`
  - Startup stats log.
  - Periodic 60s stats log:
    - `[ai_gatekeeper] db_stats {...json...}`

### Label thresholds separated from decision thresholds
- Added new labeling env/config fields:
  - `LABEL_HORIZON_MIN` (default fallback `AI_PUMP_HORIZON_MIN`)
  - `LABEL_TARGET_PCT` (default fallback `AI_PUMP_TARGET_PCT`)
  - `LABEL_MAX_DD_PCT` (default fallback `AI_MAX_DD_BEFORE_PUMP_PCT`)
- Label pipeline now uses `LABEL_*` only:
  - `/Users/minasamir/Desktop/Pump/ai_gatekeeper.py`
  - candidate storage + labeling fallback values updated.

### Training guardrails and model metadata
- Added single-class guard before fitting:
  - skip training with `reason=single_class`
  - no overwrite of `/app/models/current/model.pkl`
- Added adaptive minimum positive threshold:
  - bootstrap phase until label volume threshold.
  - new envs:
    - `MIN_POS_SAMPLES_BOOTSTRAP` (default `10`)
    - `MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS` (default `1000`)
- Added model metadata writing:
  - `/app/models/current/model_info.json`
  - `/app/models/runs/<version>/model_info.json`
  - includes version, timestamp, algorithm, features, sample counts, metrics, labeling thresholds, git SHA.

### Training backend behavior
- LightGBM is optional:
  - if unavailable, logs once and falls back to logistic regression/numpy.
- Added `brier` metric to model metrics:
  - `/Users/minasamir/Desktop/Pump/ai_model.py`

## Docker / Runtime
- Main app image now includes optional `sqlite3` package for emergency debugging:
  - `/Users/minasamir/Desktop/Pump/Dockerfile`
- Included new diagnostics module in image copy list:
  - `/Users/minasamir/Desktop/Pump/Dockerfile`

## Tests and smoke scripts
- Added GTD pure-function tests:
  - `/Users/minasamir/Desktop/Pump/tests/test_oms_gtd_utils.py`
- Extended AI config test coverage:
  - `/Users/minasamir/Desktop/Pump/tests/test_ai_config.py`
- Added smoke scripts:
  - `/Users/minasamir/Desktop/Pump/tools/smoke_gtd_no_5040.sh`
  - `/Users/minasamir/Desktop/Pump/tools/smoke_ai_labels_and_train.sh`

## Docs and env examples
- Updated:
  - `/Users/minasamir/Desktop/Pump/README.md`
  - `/Users/minasamir/Desktop/Pump/.env.pump_hunter_futures.example`

## Update: AI Gatekeeper Label Backfill + Decision Threshold Alignment

### What changed
- Added robust pending-label backfill tooling in `/Users/minasamir/Desktop/Pump/ai_store_diag.py`:
  - New command: `python ai_store_diag.py --db /app/state/pump_ai.sqlite --backfill-labels --limit 5000`
  - Computes missing label metrics for pending rows (`label/strong_pump/max_up_pct/max_dd_pct` not fully computed).
  - Uses Binance Futures klines via existing REST helper (`/Users/minasamir/Desktop/Pump/binance_rest.py`).
  - Classification now supports:
    - `success` (positive)
    - `fail` (negative)
    - `ambiguous` (metrics filled, labels remain null)
    - `insufficient_bars` (fetch/data incomplete, labels remain null)
- Added pending row accessor and richer label writes in `/Users/minasamir/Desktop/Pump/ai_store.py`:
  - `pending_label_rows(...)` for horizon-aware pending scans.
  - `upsert_label(...)` now accepts optional `mfe_pct`, `mae_pct`, `computed_ts_ms`, `labeled_ts_utc` while preserving backward compatibility.
- Improved training robustness and class-imbalance handling:
  - `/Users/minasamir/Desktop/Pump/ai_model.py` now deterministically downsamples negatives (default max 20:1 ratio) before fitting.
  - Training metrics now include raw and sampled class counts.
- Updated gatekeeper decisioning in `/Users/minasamir/Desktop/Pump/ai_gatekeeper.py`:
  - Probability threshold and watch threshold are now explicitly configurable and aligned for flow.
  - Runtime enforcement requires model readiness (`trained_samples` + positive labels minimum).
  - If model is not ready, optional fallback allows publish when score passes watch threshold.
  - Optional deterministic smoke override with `GK_FORCE_PROB`.
- Added new config/env wiring in `/Users/minasamir/Desktop/Pump/config.py`:
  - `GK_WATCH_SCORE_THRESHOLD`
  - `GK_PROB_THRESHOLD` (default `0.70`)
  - `GK_ENFORCE_MIN_POS` (default `30`)
  - `GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY` (default `1`)
  - `GK_FORCE_PROB` (optional)
  - `MIN_SAMPLES_FOR_TRAIN` (default `500`)
  - `MIN_POS_FOR_TRAIN` (default `30`)
  - `TRAIN_MAX_NEG_TO_POS_RATIO` (default `20`)
  - `LABEL_POS_UP_PCT` (default `1.2`)
  - `LABEL_NEG_UP_PCT` (default `0.4`)
  - `LABEL_MAX_DD_PCT` (default `0.8`)
- Diagnostics improvements (`/Users/minasamir/Desktop/Pump/ai_store_diag.py`):
  - Added `pending_count`, `computed_count`, `ambiguous_count`, `insufficient_bars_count`.
- Smoke updates:
  - `/Users/minasamir/Desktop/Pump/tools/smoke_ai_labels_and_train.sh` now runs backfill and checks pending/computed movement.
  - `/Users/minasamir/Desktop/Pump/tools/smoke_watch_inject.sh` now uses `GK_FORCE_PROB=0.99` + `GK_PROB_THRESHOLD=0.70` for deterministic signal publish.
- Added startup safeguard in `/Users/minasamir/Desktop/Pump/ai_gatekeeper.py` to create an `untrained` placeholder model artifact when `/app/models/current/model.pkl` is missing.
  - Prevents recurring `model not found` file-state issues.
  - Keeps prediction behavior unchanged (falls back to score while model is untrained).

## Update: Gatekeeper WATCH->SIGNAL publishing reliability (threshold/readiness alignment)

### Summary
- Fixed inconsistent WATCH published but SIGNAL held behavior by aligning threshold defaults, readiness checks, and label-count semantics.

### Code changes
- `/Users/minasamir/Desktop/Pump/config.py`
  - `GK_PROB_THRESHOLD` now defaults to `GK_WATCH_SCORE_THRESHOLD` when unset.
  - Added `GK_ENFORCE_MIN_SAMPLES` parsing and config field.
- `/Users/minasamir/Desktop/Pump/ai_store.py`
  - Added `get_label_counts(horizon_min)` with strict `labels.label` semantics:
    - `pos_label_count` = `label=1`
    - `neg_label_count` = `label=0`
    - `ambiguous_count` = `label IS NULL AND reason LIKE 'ambiguous%'`
    - `insufficient_bars_count` = `label IS NULL AND reason='insufficient_bars'`
    - `pending_count` = `label IS NULL AND reason empty`
  - `training_rows()` now uses only `labels.label IN (0,1)`.
  - `count_labels_since()` now uses only `labels.label IN (0,1)`.
- `/Users/minasamir/Desktop/Pump/ai_gatekeeper.py`
  - Readiness now uses `get_label_counts()` and `labels.label` counts.
  - Enforce decision uses:
    - `model_ready = trained_samples >= GK_ENFORCE_MIN_SAMPLES AND pos_label_count >= GK_ENFORCE_MIN_POS`
    - `enforce = AI_ENFORCE && model_ready`
  - Not-ready fallback path now explicitly publishes when score passes watch threshold and fallback is enabled.
  - Added one structured decision log per candidate:
    - `[GK_DECISION] sym dir score watch_threshold prob prob_threshold model_ready enforce pos_label_count trained_samples fallback_enabled decision reason candidate_id`
  - Added explicit threshold startup log:
    - `[ai_gatekeeper] thresholds ...`
  - Queue stats now report `signals_type=list` when key is absent but queue is logically list-backed.
- `/Users/minasamir/Desktop/Pump/ai_store_diag.py`
  - Added/updated diagnostics fields:
    - `pos_label_count`, `neg_label_count`, `strong_pump_pos_count`, `pending_count`, `ambiguous_count`, `insufficient_bars_count`
    - kept `pos_count` / `neg_count` as backward-compatible aliases to label counts.
- `/Users/minasamir/Desktop/Pump/tools/smoke_signal_publish.sh` (new)
  - Deterministic two-phase SIGNAL publish proof:
    1. readiness forced OFF + fallback ON => publish via `model_not_ready_fallback`
    2. readiness forced ON + `GK_FORCE_PROB=0.99` => publish via `prob_threshold_pass`

## Update: LightGBM support in `ai_gatekeeper` image

### What changed
- Added `/Users/minasamir/Desktop/Pump/requirements.ai_gatekeeper.txt` with `lightgbm==4.5.0`.
- Updated `/Users/minasamir/Desktop/Pump/Dockerfile`:
  - installs `libgomp1` runtime dependency.
  - upgrades `pip/setuptools/wheel` before dependency install.
  - prefers prebuilt LightGBM wheels first (`--only-binary=:all:`), then falls back to normal install.
- Added LightGBM capability metrics in `/Users/minasamir/Desktop/Pump/ai_model.py` training output:
  - `lightgbm_ok`
  - `lightgbm_selected`
- Added `/Users/minasamir/Desktop/Pump/tools/smoke_lightgbm.sh`:
  - builds and starts `ai_gatekeeper`
  - validates `import lightgbm`
  - runs a tiny LightGBM training job
  - asserts recent logs do not include `No module named 'lightgbm'`.
- Added `/Users/minasamir/Desktop/Pump/smoke_lightgbm.sh` wrapper so verification can be run as `./smoke_lightgbm.sh`.
