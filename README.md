# Pump Hunter Futures + Nautilus OMS

## Overview
Default stack is now a 3-stage pipeline with a Nautilus OMS service:
1. `pump_hunter_producer` publishes `ARM_WATCH` and (fallback) `ARM_ENTRY` events.
2. `ai_gatekeeper` decides which watch candidates become `ARM_ENTRY`.
3. `nautilus_oms` runs a live Nautilus `TradingNode` + `LiveExecutionEngine` and executes `ARM_ENTRY`.

Legacy direct execution remains available by profile/environment toggles.

## Services (`docker-compose.yml`)
Default:
- `redis`
- `pump_hunter_producer`
- `ai_gatekeeper`
- `nautilus_oms`

Legacy profiles:
- `nautilus_executor` (`--profile legacy-executor`)
- `pump_hunter_futures` (`--profile legacy-single`)

## Redis (Production)
- Redis runs from an explicit config file at `redis/redis.conf`.
- Persistence uses AOF (`appendonly yes`, `appendfsync everysec`) on a named Docker volume (`redis_data`) mounted to `/data`.
- RDB snapshots remain enabled as secondary safety.
- Container logs use Docker log rotation (`json-file`, `10m x 5`) to reduce disk-pressure risk.
- Port `6379` is not published to host by default; Redis is internal to the compose network.
- Required password:
  - set `REDIS_PASSWORD` in `env/services/redis.env`.
  - set `REDIS_URL=redis://:<password>@redis:6379/0` in `env/services/redis.env` so all services use the same auth URL.
  - Redis starts with `--requirepass "$REDIS_PASSWORD"` and healthcheck authenticates with the same password.

## Setup
```bash
cp env/services/redis.env.example env/services/redis.env
cp env/services/pump_hunter_producer.env.example env/services/pump_hunter_producer.env
cp env/services/ai_gatekeeper.env.example env/services/ai_gatekeeper.env
cp env/services/nautilus_oms.env.example env/services/nautilus_oms.env
```

Safe defaults in the example:
- `FUTURES_TESTNET=1`
- `DRY_RUN=1`
- `KILL_SWITCH=1`
- `OMS_MODE=nautilus_oms`
- `NAUTILUS_RECONCILIATION=1`

## Run
```bash
docker compose up --build
```

Optional live logs UI (Dozzle):
```bash
docker compose --profile observability up -d dozzle
```
Open `http://localhost:9999` (or override with `DOZZLE_PORT_HOST`).

Legacy executor worker instead of OMS:
```bash
docker compose --profile legacy-executor up --build nautilus_executor
```

Legacy single-service mode:
```bash
docker compose --profile legacy-single up --build pump_hunter_futures
```

If host port `8080` is already in use, override OMS host binding:
```bash
OMS_HEALTH_PORT_HOST=18080 docker compose up --build nautilus_oms
```

## OMS Execution via NautilusTrader
`nautilus_oms` uses:
- Nautilus live `TradingNode`
- Binance futures data/exec clients
- `LiveExecutionEngine` reconciliation (`NAUTILUS_RECONCILIATION=1`)
- Redis idempotency and durable arm registry
- Background reconcile loop for:
  - stale ARM expiry cancellation
  - exit repair on open positions

GTD safety for Binance Futures:
- OMS keeps its managed ARM TTL (for example 60s) for real order lifetime/cancellation.
- For exchange submission, OMS enforces GTD `goodTillDate >= now + max(OMS_GTD_MIN_AHEAD_SEC, 605)` (default `610`) to avoid Binance `-5040`.
- Expiry is rounded to the next whole second before submit.
- Expiry log on submit includes:
  - `desired_expire_utc`
  - `min_required_expire_utc`
  - `effective_expire_utc`
  - managed TTL values
  - and per-order GTD submit log:
    - `client_order_id`
    - `now_utc`
    - `expiry_utc`
    - `delta_sec`
    - `trigger_price`
    - `trigger_type`

Cancel idempotency:
- Expired cancel with Binance `-2011`/unknown-order is treated as `already gone` and not retried as a hard failure.

Binance Futures conditional/algo UX note:
- Binance now shows conditional/TPSL/Trailing orders under Stop/Conditional tabs (not Basic open orders until triggered).
- OMS reconcile checks both standard open orders and open algo orders to avoid orphan conditional orders.

Producer watch/arm staging:
- Watch candidates (`ARM_WATCH`) are published first and include OI/Funding diagnostics in `filters_snapshot`.
- By default, watch publish is not blocked by spread/recent-pump/entry-distance vetoes.
- OI/Funding enforcement stage is controlled by `PUMP_OI_ENFORCE_STAGE`:
  - `arm` (default): do not hard-block watch publish; enforce at arm/signal stage.
  - `watch`: enforce immediately at watch stage.
  - `off`: disable OI/Funding enforcement.
- Watch/arm spread controls:
  - `PUMP_WATCH_APPLY_VETO=0` (default) publishes watch candidates even when veto reasons exist.
  - `WATCH_SPREAD_MAX_BPS=30` for optional watch-stage spread veto.
  - `ARM_SPREAD_MAX_BPS=8` for strict arm-stage veto.
  - `PUMP_MAX_SPREAD_BPS` remains a backward-compatible alias for `ARM_SPREAD_MAX_BPS`.
- Producer observability:
  - Every 30s producer prints `[producer_stats]` with `scanned`, `universe`, `built`, `watch_published`, `signal_published`, and drop counters.
  - If `watch_published=0` for >120s, producer prints `[producer_warn]` with top drop reasons and active thresholds.
  - Producer startup prints `[producer_cfg]` with:
    - `AI_WATCH_SCORE_MIN`, `AI_MIN_PUMP_PROB_ARM`, `PUMP_THR_VOL_RATIO_WATCH`, `SIGNAL_MODE`, `REDIS_WATCH_QUEUE_KEY`, `REDIS_QUEUE_KEY`.
- Gatekeeper observability:
  - Decision lines use `[GK]` and include `prob`, `prob_threshold`, `watch_score_min`, decision reason, readiness, and counts.
  - OI-enforced decisions include `oi_usdt`, `oi_age_s`, `oi_error`, and active OI thresholds.
  - Every 60s gatekeeper prints `[gk_stats] processed=.. arm=.. hold=.. published=.. signals_len=..`.

Strategy ID rules:
- Preferred env: `OMS_STRATEGY_ID`
- Fallbacks: `STRATEGY_ID`, then `${TRADER_ID}-OMS`
- IDs are sanitized to always include `-` (required by Nautilus `StrategyId`)
- Startup logs show the final `strategy_id` in use

Deterministic client order IDs:
- entry: `phf-entry-<signal_id_prefix>`
- exits: `phf-exit-sl-<prefix>`, `phf-exit-tp-<prefix>`, `phf-exit-tr-<prefix>`

Health endpoint:
- `http://localhost:8080/health`
- includes: `open_positions_count`, `open_orders_count`, `exits_missing_detected`, `exits_repaired`, `last_reconcile_utc_ms`

## Operational commands
Compile check:
```bash
python -m compileall .
```

Publish a test signal:
```bash
python tools/publish_test_signal.py --symbol BTCUSDT --direction LONG
```

From running containers:
```bash
docker compose exec pump_hunter_producer python tools/publish_test_signal.py --symbol BTCUSDT --direction LONG
```

Run OMS diagnostics:
```bash
python tools/oms_diag.py --symbol BTCUSDT
```

Request immediate reconcile via Redis flag:
```bash
python tools/oms_diag.py --force-reconcile
```

Redis production validation:
```bash
docker compose up -d --build redis
docker compose logs -f --tail 50 redis
docker exec -i pump_hunter_redis redis-cli PING
docker exec -i pump_hunter_redis redis-cli INFO persistence | egrep 'aof_enabled|rdb_last_save_time|loading'
docker exec -i pump_hunter_redis ls -lah /data
```

Container-level runbook:
```bash
docker compose build nautilus_oms
docker compose up -d redis nautilus_oms
docker compose logs -f nautilus_oms
docker compose logs -f pump_hunter_producer
docker compose ps
curl http://localhost:8080/health
```

## Key env toggles
Routing:
- `OMS_MODE=nautilus_oms|legacy_rest`
- `EXECUTION_BACKEND=nautilus|legacy_rest`
- `SIGNAL_MODE=watch|arm|direct|legacy_execute`
  - `watch`: publish `ARM_WATCH` to `REDIS_WATCH_QUEUE_KEY` and let gatekeeper publish `ARM_ENTRY`.
  - `arm`: same as `watch`, plus producer can shadow-publish `ARM_ENTRY` when `AI_ENFORCE=0`.
  - `direct`: testing mode; bypass watch intentionally and publish `ARM_ENTRY` directly to `REDIS_QUEUE_KEY`.
  - `legacy_execute`: bypass Redis and execute via legacy REST path.
Gatekeeper thresholds:
- `AI_WATCH_SCORE_MIN` (watch candidate score threshold baseline)
- `AI_MIN_PUMP_PROB_ARM` (default gatekeeper probability threshold)
- `GK_WATCH_SCORE_THRESHOLD` (optional override; defaults to `AI_WATCH_SCORE_MIN`)
- `GK_PROB_THRESHOLD` (optional override; defaults to `AI_MIN_PUMP_PROB_ARM`)
- `GK_DEBUG_FORCE_ARM_ABOVE_PROB` (debug mode; if set, allows ARM when `prob >= value` and tags `meta.debug_force=true`)
- `GK_STATS_KEY` (Redis key with periodic gatekeeper stats, default `pump_hunter:gk_stats`)
- `PRODUCER_DEBUG_SAMPLE_RATE=0..1` (debug sampling of below-threshold WATCH events)
- `OI_ENFORCE_STAGE=arm|signal|off` (gatekeeper OI enforcement stage)
- `REQUIRE_OI_ON_ARM=true|false`
- `ALLOW_OI_UNKNOWN_ON_ARM=true|false`
- `OI_CACHE_TTL_SEC`
- `MIN_OI_USDT`, `MIN_OI_TO_VOL_RATIO`

OMS safety:
- `KILL_SWITCH=1|0`
- `DRY_RUN=1|0`
- Boolean env values accept: `1/0`, `true/false`, `yes/no`, `on/off`.
- `OMS_SYMBOL_ALLOWLIST=` (empty => allow all)
- `OMS_SYMBOL_ALLOWLIST=*` (explicit allow all)
- `OMS_SYMBOL_ALLOWLIST=BTCUSDT,ETHUSDT` (restrict)
- `EXECUTOR_MAX_OPEN_POSITIONS`
- `EXECUTOR_COOLDOWN_SEC`
- `EXECUTOR_MAX_TRADES_PER_DAY`

OMS behavior:
- `NAUTILUS_RECONCILIATION=1|0`
- `NAUTILUS_RECONCILIATION_LOOKBACK_MINS=0`
- `OMS_STRATEGY_ID=PHF-001-OMS`
- `TRADER_ID=PHF-001`
- `OMS_RECONCILE_INTERVAL_SEC=15`
- `OMS_REPAIR_EXITS=1`
- `OMS_MAX_REPAIR_PER_CYCLE=20`
- `OMS_USE_GTD=1|0`
- `OMS_GTD_MIN_AHEAD_SEC=610`
- `OMS_TTL_SEC=60`
- `TRIGGER_GAP_TICKS=2`
- `PUMP_MIN_ENTRY_NOTIONAL_USDT=100`

Producer OI/Funding controls:
- `PUMP_OI_ENFORCE_STAGE=arm|watch|off`
- `PUMP_MIN_OI_NOTIONAL_USDT=0` (set >0 to enforce minimum OI notional)
- `PUMP_MIN_OI_CHANGE_PCT=3.0` (backward compatible with `PUMP_OI_MIN_CHANGE_PCT`)
- `PUMP_REQUIRE_OI_ON_ARM=1`
- `PUMP_WATCH_APPLY_VETO=0|1`
- `WATCH_SPREAD_MAX_BPS=30`
- `ARM_SPREAD_MAX_BPS=8`

AI training lifecycle:
- Gatekeeper stores `ARM_WATCH` candidates in SQLite (`/app/state/pump_ai.sqlite`).
- A label loop computes labels from future 1m klines over `LABEL_HORIZON_MIN`.
- Labels are generated without requiring executed trades.
- Label thresholds are independent from trading decision thresholds:
  - `LABEL_HORIZON_MIN`
  - `LABEL_TARGET_PCT`
  - `LABEL_MAX_DD_PCT`
- Training runs daily and also after `AI_TRAIN_EVERY_N_NEW_LABELS`.
- One-shot training command:
  - `python -m ai_gatekeeper train_now [--backfill N] [--min-samples N] [--min-pos N] [--force]`
  - exit `0`: model trained and saved
  - exit `2`: model not ready (gates not met, no force)
  - exit `1`: error
- Training guardrails:
  - skip and keep current model when labels are single-class (`reason=single_class`)
  - skip when positives are below required threshold
  - bootstrap positives threshold (`MIN_POS_SAMPLES_BOOTSTRAP`) is used until labeled rows reach `MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS`
- Model artifacts are saved to:
  - `/app/models/runs/<model_version>/model.pkl`
  - `/app/models/runs/<model_version>/meta.json`
  - current pointers:
    - `/app/models/current/model.pkl`
    - `/app/models/current/version.json`
    - `/app/models/current/model_info.json`
- `model_info.json` includes version, timestamp, algorithm, features, sample counts, metrics, label thresholds, and git SHA.
- Every 60s gatekeeper logs Python-native DB diagnostics:
  - `[ai_gatekeeper] db_stats {...json...}`
- Key AI env knobs:
  - `BINANCE_FAPI_HTTP_BASE=https://demo-fapi.binance.com`
  - `AI_LABEL_MAX_PER_MIN=30`
  - `AI_LABEL_LOOKBACK_DAYS=3`
  - `AI_MIN_TRAIN_SAMPLES=200`
  - `AI_MIN_POS_SAMPLES=30`
  - `MIN_POS_SAMPLES_BOOTSTRAP=10`
  - `MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS=1000`
  - `AI_TRAIN_EVERY_N_NEW_LABELS=200`
  - `LABEL_HORIZON_MIN=10`
  - `LABEL_TARGET_PCT=3.0`
  - `LABEL_MAX_DD_PCT=1.0`

Volume permission helpers:
- `STATE_DIR_CHOWN=1`
- `PUID=1000`
- `PGID=1000`

## Logs and audit
Service logs:
```bash
docker logs -f nautilus_oms
docker logs -f pump_hunter_producer
docker logs -f ai_gatekeeper
```

Smoke-check allow-all + instrument loading:
```bash
./tools/smoke_allow_all_and_instruments.sh
```

Smoke-check GTD + AI training:
```bash
./tools/smoke_gtd_ai_patch.sh
```

Smoke-check producer watch queue + gatekeeper consume:
```bash
./tools/smoke_watch_queue.sh
```

Deterministic watch-injection smoke test:
```bash
./tools/smoke_watch_inject.sh
```

Python smoke test for watch publish pipeline:
```bash
python tools/smoke_watch_publish.py
```

Deterministic watch->signal smoke test:
```bash
python tools/smoke_watch_to_signal.py
```

Pipeline proof with relaxed thresholds:
```bash
AI_MIN_PUMP_PROB_ARM=0.50 OI_ENFORCE_STAGE=off REQUIRE_OI_ON_ARM=false docker compose up -d --build
python tools/smoke_watch_to_signal.py
```

Smoke-check GTD no -5040:
```bash
./tools/smoke_gtd_no_5040.sh
```

Smoke-check AI labels + training guard:
```bash
./tools/smoke_ai_labels_and_train.sh
```

Smoke-check one-shot train_now:
```bash
./scripts/smoke_train_now.sh
./scripts/smoke_train_not_ready.sh
```

Smoke-check LightGBM availability in `ai_gatekeeper`:
```bash
./smoke_lightgbm.sh
```

or:
```bash
./tools/smoke_lightgbm.sh
```

Quick QA for GTD + AI:
```bash
sudo docker compose up -d --build
sudo docker compose logs -f nautilus_oms | grep -i "entry gtd submit\\|rejected\\|-5040\\|already gone"
sudo docker compose logs -f ai_gatekeeper | grep -i "db_stats\\|labels_computed\\|train\\|model_version\\|model trained\\|single_class"
sudo docker compose logs -f pump_hunter_producer | grep -i "WATCH_PUB\\|WATCH_DROP\\|producer_stats\\|producer_warn"
docker exec -it ai_gatekeeper ls -la /app/models/current/
docker compose exec ai_gatekeeper python ai_store_diag.py --db /app/state/pump_ai.sqlite
docker compose exec redis redis-cli TYPE pump_hunter:watch
docker compose exec redis redis-cli LLEN pump_hunter:watch
```

Audit journal (mounted):
- `./state/trades.jsonl`

Dead letters:
- Redis list `pump_hunter:dead_letters`

## Files
- `config.py`: existing producer/legacy worker config
- `oms/config.py`: OMS env parsing
- `oms/main.py`: OMS bootstrap + TradingNode
- `oms/strategy.py`: Redis-driven strategy, order lifecycle, watchdog, self-healing
- `oms/gtd_utils.py`: pure GTD expiry clamping utilities + edge-case-safe rounding
- `oms/redis_consumer.py`: Redis consume/idempotency helpers
- `oms/schemas.py`: signal parsing helpers
- `oms/health.py`: health endpoint server
- `ai_store_diag.py`: SQLite diagnostics via Python (no sqlite CLI required)
- `tools/oms_diag.py`: diagnostics + reconcile trigger
