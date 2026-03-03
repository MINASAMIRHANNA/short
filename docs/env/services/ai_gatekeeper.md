# ai_gatekeeper

Consumes watch events, scores with model/fallback logic, and publishes gated entry signals.

Scan mode: `build_context`
Scan root: `/home/mina/projects/pump`

## Required vars
- `BINANCE_API_KEY` required=yes compose=yes code=False default=<none>
- `BINANCE_API_SECRET` required=yes compose=yes code=False default=<none>
- `BINANCE_FUTURES_TESTNET_API_KEY` required=yes compose=yes code=False default=<none>
- `BINANCE_FUTURES_TESTNET_API_SECRET` required=yes compose=yes code=False default=<none>

## Optional vars
- `AI_ARM_SCORE_FALLBACK` required=no compose=yes code=True default=0.78
- `AI_BOOTSTRAP_LABELS_PER_START` required=no compose=yes code=True default=200
- `AI_BOOTSTRAP_MODE` required=no compose=no code=True default=1
- `AI_DATA_PATH` required=no compose=yes code=True default=/app/state/pump_ai.sqlite
- `AI_ENFORCE` required=no compose=yes code=True default=1
- `AI_GATEKEEPER_ENABLED` required=no compose=yes code=True default=1
- `AI_LABEL_LOOKBACK_DAYS` required=no compose=yes code=True default=3
- `AI_LABEL_MAX_PER_MIN` required=no compose=yes code=True default=30
- `AI_LABEL_SCAN_LIMIT` required=no compose=yes code=True default=500
- `AI_MAX_DD_BEFORE_PUMP_PCT` required=no compose=yes code=True default=1.0
- `AI_MIN_POS_SAMPLES` required=no compose=yes code=True default=30
- `AI_MIN_POS_SAMPLES_BOOTSTRAP` required=no compose=no code=True default=5
- `AI_MIN_PUMP_PROB_ARM` required=no compose=yes code=True default=0.85 alias_group=prob_threshold aliases=`GK_PROB_THRESHOLD`
- `AI_MIN_TRAIN_SAMPLES` required=no compose=no code=True default=<none>
- `AI_MODEL_PATH` required=no compose=yes code=True default=/app/models/current/model.pkl
- `AI_MODEL_VERSION_PATH` required=no compose=yes code=True default=/app/models/current/version.json
- `AI_PUMP_HORIZON_MIN` required=no compose=yes code=True default=10
- `AI_PUMP_TARGET_PCT` required=no compose=yes code=True default=3.0
- `AI_TRAIN_DAILY_UTC_HOUR` required=no compose=yes code=True default=0
- `AI_TRAIN_EVERY_N_NEW_LABELS` required=no compose=yes code=True default=200
- `AI_TRAIN_MIN_SAMPLES` required=no compose=yes code=True default=500
- `AI_WATCH_SCORE_MIN` required=no compose=yes code=True default=0.7 alias_group=watch_score_threshold aliases=`GK_WATCH_SCORE_THRESHOLD`, `WATCH_SCORE_MIN`
- `ALLOW_OI_UNKNOWN_ON_ARM` required=no compose=yes code=True default=1
- `BINANCE_FAPI_HTTP_BASE` required=no compose=no code=True default=<none>
- `DRY_RUN` required=no compose=yes code=True default=1
- `FUTURES_REST_BASE` required=no compose=no code=True default=<none>
- `FUTURES_TESTNET` required=no compose=yes code=True default=1
- `GK_BOOTSTRAP_PROB_THRESHOLD` required=no compose=no code=True default=0.9
- `GK_DEBUG_FORCE_ARM_ABOVE_PROB` required=no compose=no code=True default=<none>
- `GK_ENFORCE_MIN_POS` required=no compose=yes code=True default=30
- `GK_ENFORCE_MIN_SAMPLES` required=no compose=no code=True default=<none>
- `GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY` required=no compose=yes code=True default=1
- `GK_FORCE_PROB` required=no compose=no code=True default=<none>
- `GK_PROB_THRESHOLD` required=no compose=no code=True default=<none> alias_group=prob_threshold aliases=`AI_MIN_PUMP_PROB_ARM`
- `GK_STATS_KEY` required=no compose=yes code=True default=pump_hunter:gk_stats
- `GK_WATCH_SCORE_THRESHOLD` required=no compose=yes code=True default=0.7 alias_group=watch_score_threshold aliases=`AI_WATCH_SCORE_MIN`, `WATCH_SCORE_MIN`
- `LABEL_HORIZON_MIN` required=no compose=no code=True default=<none>
- `LABEL_MAX_DD_PCT` required=no compose=yes code=True default=0.8
- `LABEL_NEG_UP_PCT` required=no compose=yes code=True default=0.4
- `LABEL_POS_UP_PCT` required=no compose=yes code=True default=1.2
- `LABEL_TARGET_PCT` required=no compose=no code=True default=<none>
- `MIN_OI_TO_VOL_RATIO` required=no compose=yes code=True default=0.0
- `MIN_OI_USDT` required=no compose=yes code=True default=0.0 alias_group=min_oi_notional aliases=`PUMP_MIN_OI_NOTIONAL_USDT`
- `MIN_POS_FOR_TRAIN` required=no compose=no code=True default=<none>
- `MIN_POS_SAMPLES_BOOTSTRAP` required=no compose=yes code=True default=5
- `MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS` required=no compose=yes code=True default=1000
- `MIN_SAMPLES_FOR_TRAIN` required=no compose=no code=True default=<none>
- `OI_CACHE_TTL_SEC` required=no compose=yes code=True default=45
- `OI_ENFORCE_STAGE` required=no compose=no code=True default=<none> alias_group=oi_enforce_stage aliases=`PUMP_OI_ENFORCE_STAGE`
- `PUMP_HTTP_TIMEOUT` required=no compose=yes code=True default=15.0
- `PUMP_MIN_OI_NOTIONAL_USDT` required=no compose=yes code=True default=0.0 alias_group=min_oi_notional aliases=`MIN_OI_USDT`
- `PUMP_OI_ENFORCE_STAGE` required=no compose=yes code=True default=arm alias_group=oi_enforce_stage aliases=`OI_ENFORCE_STAGE`
- `PUMP_REQUIRE_OI_ON_ARM` required=no compose=yes code=True default=0 alias_group=require_oi_on_arm aliases=`REQUIRE_OI_ON_ARM`
- `PUMP_THR_VOL_RATIO_WATCH` required=no compose=yes code=True default=1.8
- `REDIS_BRPOP_TIMEOUT_SEC` required=no compose=yes code=True default=5
- `REDIS_QUEUE_KEY` required=no compose=yes code=True default=pump_hunter:signals
- `REDIS_URL` required=no compose=yes code=True default=redis://redis:6379/0
- `REDIS_WATCH_QUEUE_KEY` required=no compose=yes code=True default=pump_hunter:watch
- `REQUIRE_OI_ON_ARM` required=no compose=no code=True default=<none> alias_group=require_oi_on_arm aliases=`PUMP_REQUIRE_OI_ON_ARM`
- `SIGNAL_MODE` required=no compose=yes code=True default=watch alias_group=signal_mode
- `TRAIN_MAX_NEG_TO_POS_RATIO` required=no compose=yes code=True default=20
- `WATCH_SCORE_MIN` required=no compose=yes code=True default=0.7 alias_group=watch_score_threshold aliases=`AI_WATCH_SCORE_MIN`, `GK_WATCH_SCORE_THRESHOLD`

## Secrets
- `BINANCE_API_KEY`
- `BINANCE_API_SECRET`
- `BINANCE_FUTURES_TESTNET_API_KEY`
- `BINANCE_FUTURES_TESTNET_API_SECRET`

## Legacy aliases
- `min_oi_notional`: `PUMP_MIN_OI_NOTIONAL_USDT` -> `MIN_OI_USDT` (precedence left-to-right)
- `oi_enforce_stage`: `PUMP_OI_ENFORCE_STAGE` -> `OI_ENFORCE_STAGE` (precedence left-to-right)
- `prob_threshold`: `GK_PROB_THRESHOLD` -> `AI_MIN_PUMP_PROB_ARM` (precedence left-to-right)
- `require_oi_on_arm`: `PUMP_REQUIRE_OI_ON_ARM` -> `REQUIRE_OI_ON_ARM` (precedence left-to-right)
- `signal_mode`: `SIGNAL_MODE` (precedence left-to-right)
- `watch_score_threshold`: `GK_WATCH_SCORE_THRESHOLD` -> `WATCH_SCORE_MIN` -> `AI_WATCH_SCORE_MIN` (precedence left-to-right)

## Conflicts
- None

## Where used
- `AI_ARM_SCORE_FALLBACK`: `config.py:500` `ai_arm_score_fallback=env_float("AI_ARM_SCORE_FALLBACK", 0.78),`
- `AI_BOOTSTRAP_LABELS_PER_START`: `config.py:525` `ai_bootstrap_labels_per_start=max(1, env_int("AI_BOOTSTRAP_LABELS_PER_START", 200)),`
- `AI_BOOTSTRAP_MODE`: `config.py:521` `ai_bootstrap_mode=env_bool("AI_BOOTSTRAP_MODE", "1"),`
- `AI_DATA_PATH`: `config.py:516` `ai_data_path=os.getenv("AI_DATA_PATH", "/app/state/pump_ai.sqlite").strip(),`
- `AI_ENFORCE`: `config.py:492` `ai_enforce=env_bool("AI_ENFORCE", "1"),`
- `AI_GATEKEEPER_ENABLED`: `config.py:491` `ai_gatekeeper_enabled=env_bool("AI_GATEKEEPER_ENABLED", "1"),`
- `AI_LABEL_LOOKBACK_DAYS`: `config.py:524` `ai_label_lookback_days=max(1, env_int("AI_LABEL_LOOKBACK_DAYS", 3)),`
- `AI_LABEL_MAX_PER_MIN`: `config.py:523` `ai_label_max_per_min=max(1, env_int("AI_LABEL_MAX_PER_MIN", 30)),`
- `AI_LABEL_SCAN_LIMIT`: `config.py:518` `ai_label_scan_limit=max(50, env_int("AI_LABEL_SCAN_LIMIT", 500)),`
- `AI_MAX_DD_BEFORE_PUMP_PCT`: `config.py:430` `max_dd_pct = env_float("AI_MAX_DD_BEFORE_PUMP_PCT", 1.0)`
- `AI_MIN_POS_SAMPLES`: `config.py:483` `env_int("MIN_POS_FOR_TRAIN", env_int("AI_MIN_POS_SAMPLES", 30)),`
- `AI_MIN_POS_SAMPLES_BOOTSTRAP`: `config.py:533` `env_int_any(["AI_MIN_POS_SAMPLES_BOOTSTRAP", "MIN_POS_SAMPLES_BOOTSTRAP"], 5),`
- `AI_MIN_PUMP_PROB_ARM`: `config.py:442` `gk_prob_threshold = env_float("AI_MIN_PUMP_PROB_ARM", 0.85)`
- `AI_MIN_PUMP_PROB_ARM`: `config.py:444` `gk_prob_threshold = parse_float(gk_prob_raw, env_float("AI_MIN_PUMP_PROB_ARM", 0.85))`
- `AI_MIN_PUMP_PROB_ARM`: `config.py:498` `ai_min_pump_prob_arm=env_float("AI_MIN_PUMP_PROB_ARM", 0.85),`
- `AI_MIN_TRAIN_SAMPLES`: `config.py:479` `env_int("MIN_SAMPLES_FOR_TRAIN", env_int("AI_MIN_TRAIN_SAMPLES", env_int("AI_TRAIN_MIN_SAMPLES", 500))),`
- `AI_MODEL_PATH`: `config.py:493` `ai_model_path=os.getenv("AI_MODEL_PATH", "/app/models/current/model.pkl").strip(),`
- `AI_MODEL_VERSION_PATH`: `config.py:494` `ai_model_version_path=os.getenv("AI_MODEL_VERSION_PATH", "/app/models/current/version.json").strip(),`
- `AI_PUMP_HORIZON_MIN`: `ai_store.py:185` `raw = os.getenv("AI_PUMP_HORIZON_MIN")`
- `AI_PUMP_HORIZON_MIN`: `config.py:428` `horizon_min = env_int("AI_PUMP_HORIZON_MIN", 10)`
- `AI_PUMP_TARGET_PCT`: `config.py:429` `target_pct = env_float("AI_PUMP_TARGET_PCT", 3.0)`
- `AI_TRAIN_DAILY_UTC_HOUR`: `config.py:517` `ai_train_daily_utc_hour=max(0, min(23, env_int("AI_TRAIN_DAILY_UTC_HOUR", 0))),`
- `AI_TRAIN_EVERY_N_NEW_LABELS`: `config.py:522` `ai_train_every_n_new_labels=max(1, env_int("AI_TRAIN_EVERY_N_NEW_LABELS", 200)),`
- `AI_TRAIN_MIN_SAMPLES`: `config.py:479` `env_int("MIN_SAMPLES_FOR_TRAIN", env_int("AI_MIN_TRAIN_SAMPLES", env_int("AI_TRAIN_MIN_SAMPLES", 500))),`
- `AI_WATCH_SCORE_MIN`: `config.py:436` `gk_watch_score_threshold = env_float_any(`
- `AI_WATCH_SCORE_MIN`: `config.py:499` `ai_watch_score_min=env_float("AI_WATCH_SCORE_MIN", 0.70),`
- `ALLOW_OI_UNKNOWN_ON_ARM`: `config.py:473` `allow_oi_unknown_on_arm = parse_bool(os.getenv("ALLOW_OI_UNKNOWN_ON_ARM", "1"), True)`
- `BINANCE_FAPI_HTTP_BASE`: `config.py:543` `binance_fapi_http_base=os.getenv(`
- `DRY_RUN`: `config.py:487` `dry_run=env_bool("DRY_RUN", "1"),`
- `FUTURES_REST_BASE`: `config.py:542` `rest_base=os.getenv("FUTURES_REST_BASE", _default_rest_base(futures_testnet)).strip().rstrip("/"),`
- `FUTURES_REST_BASE`: `config.py:545` `os.getenv("FUTURES_REST_BASE", _default_rest_base(futures_testnet)),`
- `FUTURES_TESTNET`: `config.py:427` `futures_testnet = env_bool("FUTURES_TESTNET", "1")`
- `GK_BOOTSTRAP_PROB_THRESHOLD`: `config.py:447` `min(1.0, env_float("GK_BOOTSTRAP_PROB_THRESHOLD", 0.90)),`
- `GK_DEBUG_FORCE_ARM_ABOVE_PROB`: `config.py:456` `gk_debug_force_arm_above_prob_raw = os.getenv("GK_DEBUG_FORCE_ARM_ABOVE_PROB")`
- `GK_ENFORCE_MIN_POS`: `config.py:504` `gk_enforce_min_pos=max(1, env_int("GK_ENFORCE_MIN_POS", 30)),`
- `GK_ENFORCE_MIN_SAMPLES`: `config.py:505` `gk_enforce_min_samples=max(1, env_int("GK_ENFORCE_MIN_SAMPLES", min_samples_for_train)),`
- `GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY`: `config.py:506` `gk_fallback_allow_if_model_not_ready=env_bool("GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY", "1"),`
- `GK_FORCE_PROB`: `config.py:449` `gk_force_prob_raw = os.getenv("GK_FORCE_PROB")`
- `GK_PROB_THRESHOLD`: `config.py:440` `gk_prob_raw = os.getenv("GK_PROB_THRESHOLD")`
- `GK_STATS_KEY`: `config.py:509` `gk_stats_key=os.getenv("GK_STATS_KEY", "pump_hunter:gk_stats").strip(),`
- `GK_WATCH_SCORE_THRESHOLD`: `config.py:436` `gk_watch_score_threshold = env_float_any(`
- `LABEL_HORIZON_MIN`: `config.py:431` `label_horizon_min = max(1, env_int("LABEL_HORIZON_MIN", horizon_min))`
- `LABEL_MAX_DD_PCT`: `config.py:433` `label_max_dd_pct = env_float("LABEL_MAX_DD_PCT", 0.8)`
- `LABEL_NEG_UP_PCT`: `config.py:435` `label_neg_up_pct = env_float("LABEL_NEG_UP_PCT", 0.4)`
- `LABEL_POS_UP_PCT`: `config.py:434` `label_pos_up_pct = env_float("LABEL_POS_UP_PCT", 1.2)`
- `LABEL_TARGET_PCT`: `config.py:432` `label_target_pct = env_float("LABEL_TARGET_PCT", target_pct)`
- `MIN_OI_TO_VOL_RATIO`: `config.py:476` `oi_min_to_vol_ratio = max(0.0, env_float("MIN_OI_TO_VOL_RATIO", 0.0))`
- `MIN_OI_USDT`: `config.py:475` `oi_min_usdt = max(0.0, env_float_any(["MIN_OI_USDT", "PUMP_MIN_OI_NOTIONAL_USDT"], 0.0))`
- `MIN_POS_FOR_TRAIN`: `config.py:483` `env_int("MIN_POS_FOR_TRAIN", env_int("AI_MIN_POS_SAMPLES", 30)),`
- `MIN_POS_SAMPLES_BOOTSTRAP`: `config.py:533` `env_int_any(["AI_MIN_POS_SAMPLES_BOOTSTRAP", "MIN_POS_SAMPLES_BOOTSTRAP"], 5),`
- `MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS`: `config.py:537` `env_int("MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS", 1000),`
- `MIN_SAMPLES_FOR_TRAIN`: `config.py:479` `env_int("MIN_SAMPLES_FOR_TRAIN", env_int("AI_MIN_TRAIN_SAMPLES", env_int("AI_TRAIN_MIN_SAMPLES", 500))),`
- `OI_CACHE_TTL_SEC`: `config.py:474` `oi_cache_ttl_sec = max(5, env_int("OI_CACHE_TTL_SEC", 45))`
- `OI_ENFORCE_STAGE`: `config.py:466` `oi_enforce_stage = os.getenv("OI_ENFORCE_STAGE", os.getenv("PUMP_OI_ENFORCE_STAGE", "arm")).strip().lower()`
- `PUMP_HTTP_TIMEOUT`: `config.py:547` `http_timeout=env_float("PUMP_HTTP_TIMEOUT", 15.0),`
- `PUMP_MIN_OI_NOTIONAL_USDT`: `config.py:475` `oi_min_usdt = max(0.0, env_float_any(["MIN_OI_USDT", "PUMP_MIN_OI_NOTIONAL_USDT"], 0.0))`
- `PUMP_OI_ENFORCE_STAGE`: `config.py:466` `oi_enforce_stage = os.getenv("OI_ENFORCE_STAGE", os.getenv("PUMP_OI_ENFORCE_STAGE", "arm")).strip().lower()`
- `PUMP_REQUIRE_OI_ON_ARM`: `config.py:470` `os.getenv("REQUIRE_OI_ON_ARM", os.getenv("PUMP_REQUIRE_OI_ON_ARM", "0")),`
- `PUMP_THR_VOL_RATIO_WATCH`: `ai_gatekeeper.py:1264` `f"PUMP_THR_VOL_RATIO_WATCH={_safe_float(os.getenv('PUMP_THR_VOL_RATIO_WATCH', '1.8'), 1.8):.3f} "`
- `REDIS_BRPOP_TIMEOUT_SEC`: `config.py:548` `brpop_timeout_sec=max(1, env_int("REDIS_BRPOP_TIMEOUT_SEC", 5)),`
- `REDIS_QUEUE_KEY`: `config.py:490` `redis_entry_queue_key=os.getenv("REDIS_QUEUE_KEY", "pump_hunter:signals").strip(),`
- `REDIS_URL`: `config.py:488` `redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0").strip(),`
- `REDIS_WATCH_QUEUE_KEY`: `config.py:489` `redis_watch_queue_key=os.getenv("REDIS_WATCH_QUEUE_KEY", "pump_hunter:watch").strip(),`
- `REQUIRE_OI_ON_ARM`: `config.py:470` `os.getenv("REQUIRE_OI_ON_ARM", os.getenv("PUMP_REQUIRE_OI_ON_ARM", "0")),`
- `SIGNAL_MODE`: `ai_gatekeeper.py:1265` `f"SIGNAL_MODE={os.getenv('SIGNAL_MODE', 'watch').strip().lower()} "`
- `TRAIN_MAX_NEG_TO_POS_RATIO`: `config.py:541` `train_max_neg_to_pos_ratio=max(1, env_int("TRAIN_MAX_NEG_TO_POS_RATIO", 20)),`
- `WATCH_SCORE_MIN`: `config.py:436` `gk_watch_score_threshold = env_float_any(`

## Example env block
```env
AI_ARM_SCORE_FALLBACK=0.78  # shared
AI_BOOTSTRAP_LABELS_PER_START=200  # shared
AI_BOOTSTRAP_MODE=1  # shared
AI_DATA_PATH=/app/state/pump_ai.sqlite  # shared
AI_ENFORCE=1  # shared
AI_GATEKEEPER_ENABLED=1  # shared
AI_LABEL_LOOKBACK_DAYS=3  # shared
AI_LABEL_MAX_PER_MIN=30  # shared
AI_LABEL_SCAN_LIMIT=500  # shared
AI_MAX_DD_BEFORE_PUMP_PCT=1.0  # shared
AI_MIN_POS_SAMPLES=30  # shared
AI_MIN_POS_SAMPLES_BOOTSTRAP=5  # shared
AI_MIN_PUMP_PROB_ARM=0.85  # shared; alias_group:prob_threshold
AI_MIN_TRAIN_SAMPLES=  # shared
AI_MODEL_PATH=/app/models/current/model.pkl  # shared
AI_MODEL_VERSION_PATH=/app/models/current/version.json  # shared
AI_PUMP_HORIZON_MIN=10  # shared
AI_PUMP_TARGET_PCT=3.0  # shared
AI_TRAIN_DAILY_UTC_HOUR=0  # shared
AI_TRAIN_EVERY_N_NEW_LABELS=200  # shared
AI_TRAIN_MIN_SAMPLES=500  # shared
AI_WATCH_SCORE_MIN=0.7  # shared; alias_group:watch_score_threshold
ALLOW_OI_UNKNOWN_ON_ARM=1  # shared
BINANCE_API_KEY=CHANGEME  # shared
BINANCE_API_SECRET=CHANGEME  # shared
BINANCE_FAPI_HTTP_BASE=  # shared
BINANCE_FUTURES_TESTNET_API_KEY=CHANGEME
BINANCE_FUTURES_TESTNET_API_SECRET=CHANGEME
DRY_RUN=1  # shared
FUTURES_REST_BASE=  # shared
FUTURES_TESTNET=1  # shared
GK_BOOTSTRAP_PROB_THRESHOLD=0.9  # shared
GK_DEBUG_FORCE_ARM_ABOVE_PROB=  # shared
GK_ENFORCE_MIN_POS=30  # shared
GK_ENFORCE_MIN_SAMPLES=  # shared
GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY=1  # shared
GK_FORCE_PROB=  # shared
GK_PROB_THRESHOLD=  # shared; alias_group:prob_threshold
GK_STATS_KEY=pump_hunter:gk_stats  # shared
GK_WATCH_SCORE_THRESHOLD=0.7  # shared; alias_group:watch_score_threshold
LABEL_HORIZON_MIN=  # shared
LABEL_MAX_DD_PCT=0.8  # shared
LABEL_NEG_UP_PCT=0.4  # shared
LABEL_POS_UP_PCT=1.2  # shared
LABEL_TARGET_PCT=  # shared
MIN_OI_TO_VOL_RATIO=0.0  # shared
MIN_OI_USDT=0.0  # shared; alias_group:min_oi_notional
MIN_POS_FOR_TRAIN=  # shared
MIN_POS_SAMPLES_BOOTSTRAP=5  # shared
MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS=1000  # shared
MIN_SAMPLES_FOR_TRAIN=  # shared
OI_CACHE_TTL_SEC=45  # shared
OI_ENFORCE_STAGE=  # shared; alias_group:oi_enforce_stage
PUMP_HTTP_TIMEOUT=15.0  # shared
PUMP_MIN_OI_NOTIONAL_USDT=0.0  # shared; alias_group:min_oi_notional
PUMP_OI_ENFORCE_STAGE=arm  # shared; alias_group:oi_enforce_stage
PUMP_REQUIRE_OI_ON_ARM=0  # shared; alias_group:require_oi_on_arm
PUMP_THR_VOL_RATIO_WATCH=1.8  # shared
REDIS_BRPOP_TIMEOUT_SEC=5  # shared
REDIS_QUEUE_KEY=pump_hunter:signals  # shared
REDIS_URL=redis://redis:6379/0  # shared
REDIS_WATCH_QUEUE_KEY=pump_hunter:watch  # shared
REQUIRE_OI_ON_ARM=  # shared; alias_group:require_oi_on_arm
SIGNAL_MODE=watch  # shared; alias_group:signal_mode
TRAIN_MAX_NEG_TO_POS_RATIO=20  # shared
WATCH_SCORE_MIN=0.7  # shared; alias_group:watch_score_threshold
```

## Shared vars
- `AI_ARM_SCORE_FALLBACK`
- `AI_BOOTSTRAP_LABELS_PER_START`
- `AI_BOOTSTRAP_MODE`
- `AI_DATA_PATH`
- `AI_ENFORCE`
- `AI_GATEKEEPER_ENABLED`
- `AI_LABEL_LOOKBACK_DAYS`
- `AI_LABEL_MAX_PER_MIN`
- `AI_LABEL_SCAN_LIMIT`
- `AI_MAX_DD_BEFORE_PUMP_PCT`
- `AI_MIN_POS_SAMPLES`
- `AI_MIN_POS_SAMPLES_BOOTSTRAP`
- `AI_MIN_PUMP_PROB_ARM`
- `AI_MIN_TRAIN_SAMPLES`
- `AI_MODEL_PATH`
- `AI_MODEL_VERSION_PATH`
- `AI_PUMP_HORIZON_MIN`
- `AI_PUMP_TARGET_PCT`
- `AI_TRAIN_DAILY_UTC_HOUR`
- `AI_TRAIN_EVERY_N_NEW_LABELS`
- `AI_TRAIN_MIN_SAMPLES`
- `AI_WATCH_SCORE_MIN`
- `ALLOW_OI_UNKNOWN_ON_ARM`
- `BINANCE_API_KEY`
- `BINANCE_API_SECRET`
- `BINANCE_FAPI_HTTP_BASE`
- `DRY_RUN`
- `FUTURES_REST_BASE`
- `FUTURES_TESTNET`
- `GK_BOOTSTRAP_PROB_THRESHOLD`
- `GK_DEBUG_FORCE_ARM_ABOVE_PROB`
- `GK_ENFORCE_MIN_POS`
- `GK_ENFORCE_MIN_SAMPLES`
- `GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY`
- `GK_FORCE_PROB`
- `GK_PROB_THRESHOLD`
- `GK_STATS_KEY`
- `GK_WATCH_SCORE_THRESHOLD`
- `LABEL_HORIZON_MIN`
- `LABEL_MAX_DD_PCT`
- `LABEL_NEG_UP_PCT`
- `LABEL_POS_UP_PCT`
- `LABEL_TARGET_PCT`
- `MIN_OI_TO_VOL_RATIO`
- `MIN_OI_USDT`
- `MIN_POS_FOR_TRAIN`
- `MIN_POS_SAMPLES_BOOTSTRAP`
- `MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS`
- `MIN_SAMPLES_FOR_TRAIN`
- `OI_CACHE_TTL_SEC`
- `OI_ENFORCE_STAGE`
- `PUMP_HTTP_TIMEOUT`
- `PUMP_MIN_OI_NOTIONAL_USDT`
- `PUMP_OI_ENFORCE_STAGE`
- `PUMP_REQUIRE_OI_ON_ARM`
- `PUMP_THR_VOL_RATIO_WATCH`
- `REDIS_BRPOP_TIMEOUT_SEC`
- `REDIS_QUEUE_KEY`
- `REDIS_URL`
- `REDIS_WATCH_QUEUE_KEY`
- `REQUIRE_OI_ON_ARM`
- `SIGNAL_MODE`
- `TRAIN_MAX_NEG_TO_POS_RATIO`
- `WATCH_SCORE_MIN`
