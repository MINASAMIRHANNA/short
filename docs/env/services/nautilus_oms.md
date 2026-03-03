# nautilus_oms

Consumes ARM_ENTRY events and manages order lifecycle plus OMS health/reconciliation.

Scan mode: `build_context`
Scan root: `/home/mina/projects/pump`

## Required vars
- `BINANCE_API_KEY` required=yes compose=yes code=True default=
- `BINANCE_API_SECRET` required=yes compose=yes code=True default=
- `BINANCE_FUTURES_TESTNET_API_KEY` required=yes compose=yes code=True default=
- `BINANCE_FUTURES_TESTNET_API_SECRET` required=yes compose=yes code=True default=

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
- `ARM_CHECK_INTERVAL_SEC` required=no compose=yes code=True default=15
- `ARM_HIGH_LOOKBACK` required=no compose=yes code=True default=3
- `ARM_SCAN_INTERVAL_SEC` required=no compose=yes code=True default=5
- `ARM_SPREAD_MAX_BPS` required=no compose=no code=True default=<none>
- `ARM_TTL_SEC` required=no compose=yes code=True default=60 alias_group=arm_ttl aliases=`PUMP_ARM_TTL_SEC`
- `BINANCE_BASE_URL_HTTP` required=no compose=no code=True default=
- `BINANCE_FAPI_HTTP_BASE` required=no compose=no code=True default=<none>
- `DEBUG_ROUNDING` required=no compose=yes code=True default=0
- `DRY_RUN` required=no compose=yes code=True default=1
- `ENABLE_SHORTS` required=no compose=yes code=True default=0
- `ENABLE_USER_STREAM` required=no compose=yes code=True default=0
- `ENTRY_BUFFER_PCT` required=no compose=yes code=True default=0.05 alias_group=entry_buffer_pct aliases=`PUMP_ENTRY_BUFFER_PCT`
- `EXECUTION_BACKEND` required=no compose=yes code=True default=nautilus
- `EXECUTOR_COOLDOWN_SEC` required=no compose=no code=True default=<none>
- `EXECUTOR_MAX_OPEN_POSITIONS` required=no compose=no code=True default=<none>
- `EXECUTOR_MAX_RETRIES` required=no compose=yes code=True default=3
- `EXECUTOR_MAX_TRADES_PER_DAY` required=no compose=yes code=True default=20
- `EXECUTOR_MODE` required=no compose=yes code=True default=nautilus_oms
- `EXECUTOR_RETRY_BACKOFF_SEC` required=no compose=yes code=True default=1.5
- `EXEC_ENGINE` required=no compose=yes code=True default=nautilus
- `EXIT_REPAIR_ENABLED` required=no compose=yes code=True default=1 alias_group=repair_exits aliases=`OMS_REPAIR_EXITS`
- `FUTURES_REST_BASE` required=no compose=no code=True default=<none>
- `FUTURES_TESTNET` required=no compose=yes code=True default=1
- `FUTURES_WS_BASE` required=no compose=no code=True default=<none>
- `GK_BOOTSTRAP_PROB_THRESHOLD` required=no compose=no code=True default=0.9
- `GK_DEBUG_FORCE_ARM_ABOVE_PROB` required=no compose=no code=True default=<none>
- `GK_ENFORCE_MIN_POS` required=no compose=yes code=True default=30
- `GK_ENFORCE_MIN_SAMPLES` required=no compose=no code=True default=<none>
- `GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY` required=no compose=yes code=True default=1
- `GK_FORCE_PROB` required=no compose=no code=True default=<none>
- `GK_PROB_THRESHOLD` required=no compose=no code=True default=<none> alias_group=prob_threshold aliases=`AI_MIN_PUMP_PROB_ARM`
- `GK_STATS_KEY` required=no compose=yes code=True default=pump_hunter:gk_stats
- `GK_WATCH_SCORE_THRESHOLD` required=no compose=yes code=True default=0.7 alias_group=watch_score_threshold aliases=`AI_WATCH_SCORE_MIN`, `WATCH_SCORE_MIN`
- `IDEMPOTENCY_TTL_SEC` required=no compose=no code=True default=<none>
- `KILL_SWITCH` required=no compose=yes code=True default=1
- `LABEL_HORIZON_MIN` required=no compose=no code=True default=<none>
- `LABEL_MAX_DD_PCT` required=no compose=yes code=True default=0.8
- `LABEL_NEG_UP_PCT` required=no compose=yes code=True default=0.4
- `LABEL_POS_UP_PCT` required=no compose=yes code=True default=1.2
- `LABEL_TARGET_PCT` required=no compose=no code=True default=<none>
- `MAX_ENTRY_DISTANCE_PCT` required=no compose=yes code=True default=0.35 alias_group=max_entry_distance_pct aliases=`PUMP_ENTRY_MAX_DISTANCE_PCT`
- `MIN_ENTRY_NOTIONAL_USDT` required=no compose=yes code=True default=100.0 alias_group=min_entry_notional aliases=`PUMP_MIN_ENTRY_NOTIONAL_USDT`
- `MIN_OI_TO_VOL_RATIO` required=no compose=yes code=True default=0.0
- `MIN_OI_USDT` required=no compose=yes code=True default=0.0 alias_group=min_oi_notional aliases=`PUMP_MIN_OI_NOTIONAL_USDT`
- `MIN_POS_FOR_TRAIN` required=no compose=no code=True default=<none>
- `MIN_POS_SAMPLES_BOOTSTRAP` required=no compose=yes code=True default=5
- `MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS` required=no compose=yes code=True default=1000
- `MIN_SAMPLES_FOR_TRAIN` required=no compose=no code=True default=<none>
- `NAUTILUS_ACCOUNT_TYPE` required=no compose=yes code=True default=usdt_future
- `NAUTILUS_CACHE_DB` required=no compose=yes code=True default=/app/cache
- `NAUTILUS_ISOLATED_MARGIN` required=no compose=no code=True default=<none>
- `NAUTILUS_RECONCILIATION` required=no compose=yes code=True default=1
- `NAUTILUS_RECONCILIATION_LOOKBACK_MINS` required=no compose=yes code=True default=0
- `NAUTILUS_STRATEGY_ID` required=no compose=no code=True default=<none> alias_group=strategy_id aliases=`OMS_STRATEGY_ID`, `STRATEGY_ID`
- `NAUTILUS_WORKING_TYPE` required=no compose=no code=True default=<none>
- `OI_CACHE_TTL_SEC` required=no compose=yes code=True default=45
- `OI_ENFORCE_STAGE` required=no compose=no code=True default=<none> alias_group=oi_enforce_stage aliases=`PUMP_OI_ENFORCE_STAGE`
- `OMS_EXIT_REPAIR_MIN_INTERVAL_SEC` required=no compose=no code=True default=30
- `OMS_EXIT_STATE_TTL_SEC` required=no compose=no code=True default=<none>
- `OMS_GTD_MIN_AHEAD_SEC` required=no compose=yes code=True default=610
- `OMS_HEALTH_HOST` required=no compose=yes code=True default=0.0.0.0
- `OMS_HEALTH_PORT` required=no compose=yes code=True default=8080
- `OMS_MAX_REPAIR_PER_CYCLE` required=no compose=yes code=True default=20
- `OMS_MODE` required=no compose=yes code=True default=<none>
- `OMS_OPEN_CHECK_INTERVAL_SEC` required=no compose=no code=True default=0
- `OMS_RECONCILE_INTERVAL_SEC` required=no compose=yes code=True default=15
- `OMS_REPAIR_EXITS` required=no compose=no code=True default=<none> alias_group=repair_exits aliases=`EXIT_REPAIR_ENABLED`
- `OMS_SNAPSHOT_ORDERS` required=no compose=no code=True default=0
- `OMS_STRATEGY_ID` required=no compose=no code=True default=<none> alias_group=strategy_id aliases=`NAUTILUS_STRATEGY_ID`, `STRATEGY_ID`
- `OMS_SYMBOL_ALLOWLIST` required=no compose=no code=True default=<none>
- `OMS_TTL_SEC` required=no compose=yes code=True default=60
- `OMS_USE_BRACKET_ENTRY` required=no compose=yes code=True default=1
- `OMS_USE_GTD` required=no compose=yes code=True default=1
- `PGID` required=no compose=yes code=True default=1000
- `PRODUCER_DEBUG_SAMPLE_RATE` required=no compose=yes code=True default=0.0
- `PUID` required=no compose=yes code=True default=1000
- `PUMP_ARM_TTL_SEC` required=no compose=yes code=True default=60 alias_group=arm_ttl aliases=`ARM_TTL_SEC`
- `PUMP_CLEANUP_INTERVAL_SEC` required=no compose=yes code=True default=60
- `PUMP_COOLDOWN_MINUTES` required=no compose=yes code=True default=60
- `PUMP_ENABLE_FUNDING_FILTER` required=no compose=yes code=True default=1
- `PUMP_ENABLE_OI_FILTER` required=no compose=yes code=True default=1
- `PUMP_ENABLE_TP` required=no compose=yes code=True default=1
- `PUMP_ENABLE_TRAILING` required=no compose=yes code=True default=1
- `PUMP_ENTRY_BUFFER_PCT` required=no compose=yes code=True default=0.05 alias_group=entry_buffer_pct aliases=`ENTRY_BUFFER_PCT`
- `PUMP_ENTRY_MAX_DISTANCE_PCT` required=no compose=yes code=True default=0.35 alias_group=max_entry_distance_pct aliases=`MAX_ENTRY_DISTANCE_PCT`
- `PUMP_EXCLUDE` required=no compose=no code=True default=
- `PUMP_FUNDING_ABS_MAX` required=no compose=yes code=True default=0.01
- `PUMP_FUNDING_MAX_LONG` required=no compose=yes code=True default=0.0025
- `PUMP_FUNDING_MIN_SHORT` required=no compose=no code=True default=<none>
- `PUMP_FUNDING_REFRESH_SEC` required=no compose=yes code=True default=60
- `PUMP_HTTP_TIMEOUT` required=no compose=yes code=True default=15.0
- `PUMP_INTERVAL` required=no compose=yes code=True default=1m
- `PUMP_ISOLATED_MARGIN` required=no compose=yes code=True default=1
- `PUMP_KLINES_LIMIT` required=no compose=yes code=True default=200
- `PUMP_LEVERAGE` required=no compose=yes code=True default=5
- `PUMP_MAX_OPEN_POSITIONS` required=no compose=yes code=True default=1
- `PUMP_MAX_SPREAD_BPS` required=no compose=yes code=True default=8.0
- `PUMP_MIN_ENTRY_NOTIONAL_USDT` required=no compose=yes code=True default=100.0 alias_group=min_entry_notional aliases=`MIN_ENTRY_NOTIONAL_USDT`
- `PUMP_MIN_OI_CHANGE_PCT` required=no compose=yes code=True default=3.0
- `PUMP_MIN_OI_NOTIONAL_USDT` required=no compose=yes code=True default=0.0 alias_group=min_oi_notional aliases=`MIN_OI_USDT`
- `PUMP_MIN_QUOTE_VOL_24H` required=no compose=yes code=True default=8000000.0
- `PUMP_OI_ALLOW_INSUFFICIENT` required=no compose=yes code=True default=0
- `PUMP_OI_ENFORCE_STAGE` required=no compose=yes code=True default=arm alias_group=oi_enforce_stage aliases=`OI_ENFORCE_STAGE`
- `PUMP_OI_MIN_CHANGE_PCT` required=no compose=yes code=True default=3.0
- `PUMP_OI_MIN_NOTIONAL_USDT` required=no compose=yes code=True default=0.0
- `PUMP_OI_REFRESH_SEC` required=no compose=yes code=True default=60
- `PUMP_OI_WINDOW_MINUTES` required=no compose=yes code=True default=15
- `PUMP_RECENT_LOOKBACK` required=no compose=yes code=True default=5
- `PUMP_REQUIRE_OI_ON_ARM` required=no compose=yes code=True default=1 alias_group=require_oi_on_arm aliases=`REQUIRE_OI_ON_ARM`
- `PUMP_SCORE_MIN_ARM` required=no compose=yes code=True default=0.75
- `PUMP_SKIP_RECENT_PCT` required=no compose=yes code=True default=1.5
- `PUMP_SKIP_RECENT_PUMP_PCT` required=no compose=yes code=True default=1.5
- `PUMP_SL_PCT` required=no compose=yes code=True default=1.0
- `PUMP_STATE_PATH` required=no compose=yes code=True default=./pump_futures_state.json
- `PUMP_SYMBOL_ALLOWLIST` required=no compose=no code=True default=
- `PUMP_THR_BB_PCT_B_MIN` required=no compose=yes code=True default=0.6
- `PUMP_THR_PRICE_POS_MIN` required=no compose=yes code=True default=0.55
- `PUMP_THR_RET1_MAX_PCT` required=no compose=yes code=True default=1.2
- `PUMP_THR_RSI_MAX` required=no compose=yes code=True default=78.0
- `PUMP_THR_RSI_MIN` required=no compose=yes code=True default=52.0
- `PUMP_THR_VOL_RATIO_ENTRY` required=no compose=yes code=True default=2.5
- `PUMP_THR_VOL_RATIO_WATCH` required=no compose=yes code=True default=1.8
- `PUMP_TP_PCT` required=no compose=yes code=True default=2.0
- `PUMP_TRAIL_ACTIVATE_PCT` required=no compose=yes code=True default=0.8
- `PUMP_TRAIL_CALLBACK_RATE` required=no compose=yes code=True default=0.8
- `PUMP_TRIGGER_GAP_TICKS` required=no compose=yes code=True default=2 alias_group=trigger_gap_ticks aliases=`TRIGGER_GAP_TICKS`
- `PUMP_UNIVERSE_TOP_N` required=no compose=yes code=True default=60
- `PUMP_USDT_NOTIONAL_PER_TRADE` required=no compose=yes code=True default=120.0
- `PUMP_WATCH_APPLY_VETO` required=no compose=yes code=True default=0
- `PUMP_WORKING_TYPE` required=no compose=yes code=True default=MARK_PRICE
- `PUMP_WS_MAX_STREAMS_PER_CONN` required=no compose=yes code=True default=40
- `PUMP_WS_RECONNECT_MAX` required=no compose=yes code=True default=30.0
- `PUMP_WS_RECONNECT_MIN` required=no compose=yes code=True default=1.0
- `REDIS_BRPOP_TIMEOUT_SEC` required=no compose=yes code=True default=5
- `REDIS_DLQ_KEY` required=no compose=yes code=True default=pump_hunter:dead_letters
- `REDIS_PROCESSED_PREFIX` required=no compose=yes code=True default=processed:
- `REDIS_QUEUE_KEY` required=no compose=yes code=True default=pump_hunter:signals
- `REDIS_URL` required=no compose=yes code=True default=redis://redis:6379/0
- `REDIS_WATCH_QUEUE_KEY` required=no compose=yes code=True default=pump_hunter:watch
- `REQUIRE_OI_ON_ARM` required=no compose=no code=True default=<none> alias_group=require_oi_on_arm aliases=`PUMP_REQUIRE_OI_ON_ARM`
- `SAFETY_CLOSE_ON_EXIT_FAIL` required=no compose=yes code=True default=0
- `SCORE_MIN_ARM` required=no compose=yes code=True default=0.75
- `SHORT_EXTRA_SCORE` required=no compose=yes code=True default=0.1
- `SIGNAL_MODE` required=no compose=yes code=True default=arm alias_group=signal_mode
- `STATE_DIR_CHOWN` required=no compose=yes code=True default=0
- `STRATEGY_ID` required=no compose=no code=True default=<none> alias_group=strategy_id aliases=`NAUTILUS_STRATEGY_ID`, `OMS_STRATEGY_ID`
- `TRADER_ID` required=no compose=yes code=True default=PHF-001
- `TRADE_JOURNAL_PATH` required=no compose=yes code=True default=/app/state/trades.jsonl
- `TRAIN_MAX_NEG_TO_POS_RATIO` required=no compose=yes code=True default=20
- `TRIGGER_GAP_TICKS` required=no compose=yes code=True default=2 alias_group=trigger_gap_ticks aliases=`PUMP_TRIGGER_GAP_TICKS`
- `WATCH_SCORE_MIN` required=no compose=yes code=True default=0.7 alias_group=watch_score_threshold aliases=`AI_WATCH_SCORE_MIN`, `GK_WATCH_SCORE_THRESHOLD`
- `WATCH_SPREAD_MAX_BPS` required=no compose=yes code=True default=30.0

## Secrets
- `BINANCE_API_KEY`
- `BINANCE_API_SECRET`
- `BINANCE_FUTURES_TESTNET_API_KEY`
- `BINANCE_FUTURES_TESTNET_API_SECRET`

## Legacy aliases
- `arm_ttl`: `PUMP_ARM_TTL_SEC` -> `ARM_TTL_SEC` (precedence left-to-right)
- `entry_buffer_pct`: `PUMP_ENTRY_BUFFER_PCT` -> `ENTRY_BUFFER_PCT` (precedence left-to-right)
- `max_entry_distance_pct`: `PUMP_ENTRY_MAX_DISTANCE_PCT` -> `MAX_ENTRY_DISTANCE_PCT` (precedence left-to-right)
- `min_entry_notional`: `PUMP_MIN_ENTRY_NOTIONAL_USDT` -> `MIN_ENTRY_NOTIONAL_USDT` (precedence left-to-right)
- `min_oi_notional`: `PUMP_MIN_OI_NOTIONAL_USDT` -> `MIN_OI_USDT` (precedence left-to-right)
- `oi_enforce_stage`: `PUMP_OI_ENFORCE_STAGE` -> `OI_ENFORCE_STAGE` (precedence left-to-right)
- `prob_threshold`: `GK_PROB_THRESHOLD` -> `AI_MIN_PUMP_PROB_ARM` (precedence left-to-right)
- `repair_exits`: `OMS_REPAIR_EXITS` -> `EXIT_REPAIR_ENABLED` (precedence left-to-right)
- `require_oi_on_arm`: `PUMP_REQUIRE_OI_ON_ARM` -> `REQUIRE_OI_ON_ARM` (precedence left-to-right)
- `signal_mode`: `SIGNAL_MODE` (precedence left-to-right)
- `strategy_id`: `OMS_STRATEGY_ID` -> `STRATEGY_ID` -> `NAUTILUS_STRATEGY_ID` (precedence left-to-right)
- `trigger_gap_ticks`: `PUMP_TRIGGER_GAP_TICKS` -> `TRIGGER_GAP_TICKS` (precedence left-to-right)
- `watch_score_threshold`: `GK_WATCH_SCORE_THRESHOLD` -> `WATCH_SCORE_MIN` -> `AI_WATCH_SCORE_MIN` (precedence left-to-right)

## Conflicts
- None

## Where used
- `AI_ARM_SCORE_FALLBACK`: `config.py:382` `ai_arm_score_fallback=env_float("AI_ARM_SCORE_FALLBACK", 0.78),`
- `AI_ARM_SCORE_FALLBACK`: `config.py:500` `ai_arm_score_fallback=env_float("AI_ARM_SCORE_FALLBACK", 0.78),`
- `AI_BOOTSTRAP_LABELS_PER_START`: `config.py:525` `ai_bootstrap_labels_per_start=max(1, env_int("AI_BOOTSTRAP_LABELS_PER_START", 200)),`
- `AI_BOOTSTRAP_MODE`: `config.py:521` `ai_bootstrap_mode=env_bool("AI_BOOTSTRAP_MODE", "1"),`
- `AI_DATA_PATH`: `config.py:384` `ai_data_path=os.getenv("AI_DATA_PATH", "/app/state/pump_ai.sqlite").strip(),`
- `AI_DATA_PATH`: `config.py:516` `ai_data_path=os.getenv("AI_DATA_PATH", "/app/state/pump_ai.sqlite").strip(),`
- `AI_ENFORCE`: `config.py:379` `ai_enforce=env_bool("AI_ENFORCE", "1"),`
- `AI_ENFORCE`: `config.py:492` `ai_enforce=env_bool("AI_ENFORCE", "1"),`
- `AI_GATEKEEPER_ENABLED`: `config.py:378` `ai_gatekeeper_enabled=env_bool("AI_GATEKEEPER_ENABLED", "1"),`
- `AI_GATEKEEPER_ENABLED`: `config.py:491` `ai_gatekeeper_enabled=env_bool("AI_GATEKEEPER_ENABLED", "1"),`
- `AI_LABEL_LOOKBACK_DAYS`: `config.py:524` `ai_label_lookback_days=max(1, env_int("AI_LABEL_LOOKBACK_DAYS", 3)),`
- `AI_LABEL_MAX_PER_MIN`: `config.py:523` `ai_label_max_per_min=max(1, env_int("AI_LABEL_MAX_PER_MIN", 30)),`
- `AI_LABEL_SCAN_LIMIT`: `config.py:518` `ai_label_scan_limit=max(50, env_int("AI_LABEL_SCAN_LIMIT", 500)),`
- `AI_MAX_DD_BEFORE_PUMP_PCT`: `config.py:430` `max_dd_pct = env_float("AI_MAX_DD_BEFORE_PUMP_PCT", 1.0)`
- `AI_MIN_POS_SAMPLES`: `config.py:483` `env_int("MIN_POS_FOR_TRAIN", env_int("AI_MIN_POS_SAMPLES", 30)),`
- `AI_MIN_POS_SAMPLES_BOOTSTRAP`: `config.py:533` `env_int_any(["AI_MIN_POS_SAMPLES_BOOTSTRAP", "MIN_POS_SAMPLES_BOOTSTRAP"], 5),`
- `AI_MIN_PUMP_PROB_ARM`: `config.py:381` `ai_min_pump_prob_arm=env_float("AI_MIN_PUMP_PROB_ARM", 0.85),`
- `AI_MIN_PUMP_PROB_ARM`: `config.py:442` `gk_prob_threshold = env_float("AI_MIN_PUMP_PROB_ARM", 0.85)`
- `AI_MIN_PUMP_PROB_ARM`: `config.py:444` `gk_prob_threshold = parse_float(gk_prob_raw, env_float("AI_MIN_PUMP_PROB_ARM", 0.85))`
- `AI_MIN_PUMP_PROB_ARM`: `config.py:498` `ai_min_pump_prob_arm=env_float("AI_MIN_PUMP_PROB_ARM", 0.85),`
- `AI_MIN_TRAIN_SAMPLES`: `config.py:479` `env_int("MIN_SAMPLES_FOR_TRAIN", env_int("AI_MIN_TRAIN_SAMPLES", env_int("AI_TRAIN_MIN_SAMPLES", 500))),`
- `AI_MODEL_PATH`: `config.py:493` `ai_model_path=os.getenv("AI_MODEL_PATH", "/app/models/current/model.pkl").strip(),`
- `AI_MODEL_VERSION_PATH`: `config.py:494` `ai_model_version_path=os.getenv("AI_MODEL_VERSION_PATH", "/app/models/current/version.json").strip(),`
- `AI_PUMP_HORIZON_MIN`: `config.py:428` `horizon_min = env_int("AI_PUMP_HORIZON_MIN", 10)`
- `AI_PUMP_TARGET_PCT`: `config.py:429` `target_pct = env_float("AI_PUMP_TARGET_PCT", 3.0)`
- `AI_TRAIN_DAILY_UTC_HOUR`: `config.py:517` `ai_train_daily_utc_hour=max(0, min(23, env_int("AI_TRAIN_DAILY_UTC_HOUR", 0))),`
- `AI_TRAIN_EVERY_N_NEW_LABELS`: `config.py:522` `ai_train_every_n_new_labels=max(1, env_int("AI_TRAIN_EVERY_N_NEW_LABELS", 200)),`
- `AI_TRAIN_MIN_SAMPLES`: `config.py:479` `env_int("MIN_SAMPLES_FOR_TRAIN", env_int("AI_MIN_TRAIN_SAMPLES", env_int("AI_TRAIN_MIN_SAMPLES", 500))),`
- `AI_WATCH_SCORE_MIN`: `config.py:380` `ai_watch_score_min=env_float_any(["WATCH_SCORE_MIN", "AI_WATCH_SCORE_MIN"], 0.70),`
- `AI_WATCH_SCORE_MIN`: `config.py:436` `gk_watch_score_threshold = env_float_any(`
- `AI_WATCH_SCORE_MIN`: `config.py:499` `ai_watch_score_min=env_float("AI_WATCH_SCORE_MIN", 0.70),`
- `ALLOW_OI_UNKNOWN_ON_ARM`: `config.py:473` `allow_oi_unknown_on_arm = parse_bool(os.getenv("ALLOW_OI_UNKNOWN_ON_ARM", "1"), True)`
- `ARM_CHECK_INTERVAL_SEC`: `oms/config.py:244` `env_int_any(["OMS_RECONCILE_INTERVAL_SEC", "ARM_CHECK_INTERVAL_SEC"], 15),`
- `ARM_CHECK_INTERVAL_SEC`: `oms/config.py:252` `env_int_any(["OMS_RECONCILE_INTERVAL_SEC", "ARM_CHECK_INTERVAL_SEC"], 15),`
- `ARM_HIGH_LOOKBACK`: `config.py:365` `arm_high_lookback=env_int("ARM_HIGH_LOOKBACK", 3),`
- `ARM_SCAN_INTERVAL_SEC`: `config.py:416` `arm_scan_interval_sec=env_int("ARM_SCAN_INTERVAL_SEC", 5),`
- `ARM_SPREAD_MAX_BPS`: `config.py:303` `arm_spread_bps = env_float("ARM_SPREAD_MAX_BPS", legacy_spread_bps)`
- `ARM_TTL_SEC`: `config.py:364` `arm_ttl_sec=env_int_any(["PUMP_ARM_TTL_SEC", "ARM_TTL_SEC"], 60),`
- `ARM_TTL_SEC`: `oms/config.py:264` `oms_ttl_sec=max(1, env_int_any(["OMS_TTL_SEC", "PUMP_ARM_TTL_SEC", "ARM_TTL_SEC"], 60)),`
- `BINANCE_API_KEY`: `config.py:313` `api_key=os.getenv("BINANCE_API_KEY", "").strip(),`
- `BINANCE_API_KEY`: `config.py:418` `api_key=os.getenv("BINANCE_API_KEY", "").strip(),`
- `BINANCE_API_KEY`: `oms/config.py:238` `api_key=os.getenv("BINANCE_API_KEY", "").strip(),`
- `BINANCE_API_SECRET`: `config.py:314` `api_secret=os.getenv("BINANCE_API_SECRET", "").strip(),`
- `BINANCE_API_SECRET`: `config.py:419` `api_secret=os.getenv("BINANCE_API_SECRET", "").strip(),`
- `BINANCE_API_SECRET`: `oms/config.py:239` `api_secret=os.getenv("BINANCE_API_SECRET", "").strip(),`
- `BINANCE_BASE_URL_HTTP`: `nautilus_executor_worker.py:115` `base_url = os.getenv("BINANCE_BASE_URL_HTTP", "").strip() or get_http_base_url(`
- `BINANCE_FAPI_HTTP_BASE`: `config.py:543` `binance_fapi_http_base=os.getenv(`
- `BINANCE_FUTURES_TESTNET_API_KEY`: `config.py:420` `futures_testnet_api_key=os.getenv("BINANCE_FUTURES_TESTNET_API_KEY", "").strip(),`
- `BINANCE_FUTURES_TESTNET_API_KEY`: `oms/config.py:240` `futures_testnet_api_key=os.getenv("BINANCE_FUTURES_TESTNET_API_KEY", "").strip(),`
- `BINANCE_FUTURES_TESTNET_API_SECRET`: `config.py:421` `futures_testnet_api_secret=os.getenv("BINANCE_FUTURES_TESTNET_API_SECRET", "").strip(),`
- `BINANCE_FUTURES_TESTNET_API_SECRET`: `oms/config.py:241` `futures_testnet_api_secret=os.getenv("BINANCE_FUTURES_TESTNET_API_SECRET", "").strip(),`
- `DEBUG_ROUNDING`: `nautilus_executor_worker.py:81` `return os.getenv("DEBUG_ROUNDING", "0").strip().lower() in {"1", "true", "yes", "on"}`
- `DEBUG_ROUNDING`: `oms/strategy.py:97` `return env_bool("DEBUG_ROUNDING", "0")`
- `DRY_RUN`: `config.py:307` `dry_run=env_bool("DRY_RUN", "1"),`
- `DRY_RUN`: `config.py:396` `dry_run=env_bool("DRY_RUN", "1"),`
- `DRY_RUN`: `config.py:487` `dry_run=env_bool("DRY_RUN", "1"),`
- `DRY_RUN`: `oms/config.py:223` `dry_run=env_bool("DRY_RUN", "1"),`
- `ENABLE_SHORTS`: `config.py:339` `enable_shorts=env_bool("ENABLE_SHORTS", "0"),`
- `ENABLE_USER_STREAM`: `config.py:376` `enable_user_stream=env_bool("ENABLE_USER_STREAM", "0"),`
- `ENTRY_BUFFER_PCT`: `config.py:366` `entry_buffer_pct=env_float_any(["PUMP_ENTRY_BUFFER_PCT", "ENTRY_BUFFER_PCT"], 0.05),`
- `EXECUTION_BACKEND`: `config.py:291` `execution_backend = os.getenv("EXECUTION_BACKEND", "nautilus").strip().lower()`
- `EXECUTOR_COOLDOWN_SEC`: `config.py:413` `cooldown_sec=env_int("EXECUTOR_COOLDOWN_SEC", env_int("PUMP_COOLDOWN_MINUTES", 60) * 60),`
- `EXECUTOR_COOLDOWN_SEC`: `oms/config.py:258` `cooldown_sec=max(0, env_int("EXECUTOR_COOLDOWN_SEC", env_int("PUMP_COOLDOWN_MINUTES", 60) * 60)),`
- `EXECUTOR_MAX_OPEN_POSITIONS`: `config.py:412` `max_open_positions=env_int("EXECUTOR_MAX_OPEN_POSITIONS", env_int("PUMP_MAX_OPEN_POSITIONS", 1)),`
- `EXECUTOR_MAX_OPEN_POSITIONS`: `oms/config.py:257` `max_open_positions=env_int("EXECUTOR_MAX_OPEN_POSITIONS", env_int("PUMP_MAX_OPEN_POSITIONS", 1)),`
- `EXECUTOR_MAX_RETRIES`: `config.py:402` `max_retries=env_int("EXECUTOR_MAX_RETRIES", 3),`
- `EXECUTOR_MAX_RETRIES`: `oms/config.py:230` `max_retries=env_int("EXECUTOR_MAX_RETRIES", 3),`
- `EXECUTOR_MAX_TRADES_PER_DAY`: `config.py:414` `max_trades_per_day=env_int("EXECUTOR_MAX_TRADES_PER_DAY", 20),`
- `EXECUTOR_MAX_TRADES_PER_DAY`: `oms/config.py:259` `max_trades_per_day=max(1, env_int("EXECUTOR_MAX_TRADES_PER_DAY", 20)),`
- `EXECUTOR_MODE`: `oms/config.py:196` `oms_mode = os.getenv("OMS_MODE", os.getenv("EXECUTOR_MODE", "nautilus_oms")).strip().lower()`
- `EXECUTOR_RETRY_BACKOFF_SEC`: `config.py:403` `retry_backoff_sec=env_float("EXECUTOR_RETRY_BACKOFF_SEC", 1.5),`
- `EXECUTOR_RETRY_BACKOFF_SEC`: `oms/config.py:231` `retry_backoff_sec=env_float("EXECUTOR_RETRY_BACKOFF_SEC", 1.5),`
- `EXEC_ENGINE`: `config.py:390` `exec_engine = os.getenv("EXEC_ENGINE", "nautilus").strip().lower()`
- `EXIT_REPAIR_ENABLED`: `oms/config.py:246` `repair_exits=env_bool("OMS_REPAIR_EXITS", os.getenv("EXIT_REPAIR_ENABLED", "1")),`
- `EXIT_REPAIR_ENABLED`: `oms/config.py:254` `exit_repair_enabled=env_bool("OMS_REPAIR_EXITS", os.getenv("EXIT_REPAIR_ENABLED", "1")),`
- `FUTURES_REST_BASE`: `config.py:315` `rest_base=os.getenv("FUTURES_REST_BASE", _default_rest_base(futures_testnet)).strip().rstrip("/"),`
- `FUTURES_REST_BASE`: `config.py:417` `rest_base=os.getenv("FUTURES_REST_BASE", _default_rest_base(futures_testnet)).strip().rstrip("/"),`
- `FUTURES_REST_BASE`: `config.py:542` `rest_base=os.getenv("FUTURES_REST_BASE", _default_rest_base(futures_testnet)).strip().rstrip("/"),`
- `FUTURES_REST_BASE`: `config.py:545` `os.getenv("FUTURES_REST_BASE", _default_rest_base(futures_testnet)),`
- `FUTURES_REST_BASE`: `oms/config.py:236` `rest_base=os.getenv("FUTURES_REST_BASE", _default_rest_base(futures_testnet)).strip().rstrip("/"),`
- `FUTURES_TESTNET`: `config.py:290` `futures_testnet = env_bool("FUTURES_TESTNET", "1")`
- `FUTURES_TESTNET`: `config.py:389` `futures_testnet = env_bool("FUTURES_TESTNET", "1")`
- `FUTURES_TESTNET`: `config.py:427` `futures_testnet = env_bool("FUTURES_TESTNET", "1")`
- `FUTURES_TESTNET`: `oms/config.py:194` `futures_testnet = env_bool("FUTURES_TESTNET", "1")`
- `FUTURES_WS_BASE`: `config.py:316` `ws_base=os.getenv("FUTURES_WS_BASE", _default_ws_base(futures_testnet)).strip().rstrip("/"),`
- `FUTURES_WS_BASE`: `oms/config.py:237` `ws_base=os.getenv("FUTURES_WS_BASE", _default_ws_base(futures_testnet)).strip().rstrip("/"),`
- `GK_BOOTSTRAP_PROB_THRESHOLD`: `config.py:447` `min(1.0, env_float("GK_BOOTSTRAP_PROB_THRESHOLD", 0.90)),`
- `GK_DEBUG_FORCE_ARM_ABOVE_PROB`: `config.py:456` `gk_debug_force_arm_above_prob_raw = os.getenv("GK_DEBUG_FORCE_ARM_ABOVE_PROB")`
- `GK_ENFORCE_MIN_POS`: `config.py:504` `gk_enforce_min_pos=max(1, env_int("GK_ENFORCE_MIN_POS", 30)),`
- `GK_ENFORCE_MIN_SAMPLES`: `config.py:505` `gk_enforce_min_samples=max(1, env_int("GK_ENFORCE_MIN_SAMPLES", min_samples_for_train)),`
- `GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY`: `config.py:506` `gk_fallback_allow_if_model_not_ready=env_bool("GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY", "1"),`
- `GK_FORCE_PROB`: `config.py:449` `gk_force_prob_raw = os.getenv("GK_FORCE_PROB")`
- `GK_PROB_THRESHOLD`: `config.py:440` `gk_prob_raw = os.getenv("GK_PROB_THRESHOLD")`
- `GK_STATS_KEY`: `config.py:509` `gk_stats_key=os.getenv("GK_STATS_KEY", "pump_hunter:gk_stats").strip(),`
- `GK_WATCH_SCORE_THRESHOLD`: `config.py:436` `gk_watch_score_threshold = env_float_any(`
- `IDEMPOTENCY_TTL_SEC`: `config.py:401` `idempotency_ttl_sec=env_int("IDEMPOTENCY_TTL_SEC", 7 * 24 * 60 * 60),`
- `IDEMPOTENCY_TTL_SEC`: `oms/config.py:229` `idempotency_ttl_sec=env_int("IDEMPOTENCY_TTL_SEC", 7 * 24 * 60 * 60),`
- `KILL_SWITCH`: `config.py:409` `kill_switch=env_bool("KILL_SWITCH", "1"),`
- `KILL_SWITCH`: `oms/config.py:224` `kill_switch=env_bool("KILL_SWITCH", "1"),`
- `LABEL_HORIZON_MIN`: `config.py:431` `label_horizon_min = max(1, env_int("LABEL_HORIZON_MIN", horizon_min))`
- `LABEL_MAX_DD_PCT`: `config.py:433` `label_max_dd_pct = env_float("LABEL_MAX_DD_PCT", 0.8)`
- `LABEL_NEG_UP_PCT`: `config.py:435` `label_neg_up_pct = env_float("LABEL_NEG_UP_PCT", 0.4)`
- `LABEL_POS_UP_PCT`: `config.py:434` `label_pos_up_pct = env_float("LABEL_POS_UP_PCT", 1.2)`
- `LABEL_TARGET_PCT`: `config.py:432` `label_target_pct = env_float("LABEL_TARGET_PCT", target_pct)`
- `MAX_ENTRY_DISTANCE_PCT`: `config.py:373` `max_entry_distance_pct=env_float_any(["PUMP_ENTRY_MAX_DISTANCE_PCT", "MAX_ENTRY_DISTANCE_PCT"], 0.35),`
- `MIN_ENTRY_NOTIONAL_USDT`: `config.py:329` `min_entry_notional_usdt=env_float_any(["PUMP_MIN_ENTRY_NOTIONAL_USDT", "MIN_ENTRY_NOTIONAL_USDT"], 100.0),`
- `MIN_ENTRY_NOTIONAL_USDT`: `config.py:410` `min_entry_notional_usdt=env_float_any(["PUMP_MIN_ENTRY_NOTIONAL_USDT", "MIN_ENTRY_NOTIONAL_USDT"], 100.0),`
- `MIN_ENTRY_NOTIONAL_USDT`: `oms/config.py:256` `min_entry_notional_usdt=env_float_any(["PUMP_MIN_ENTRY_NOTIONAL_USDT", "MIN_ENTRY_NOTIONAL_USDT"], 100.0),`
- `MIN_OI_TO_VOL_RATIO`: `config.py:476` `oi_min_to_vol_ratio = max(0.0, env_float("MIN_OI_TO_VOL_RATIO", 0.0))`
- `MIN_OI_USDT`: `config.py:475` `oi_min_usdt = max(0.0, env_float_any(["MIN_OI_USDT", "PUMP_MIN_OI_NOTIONAL_USDT"], 0.0))`
- `MIN_POS_FOR_TRAIN`: `config.py:483` `env_int("MIN_POS_FOR_TRAIN", env_int("AI_MIN_POS_SAMPLES", 30)),`
- `MIN_POS_SAMPLES_BOOTSTRAP`: `config.py:533` `env_int_any(["AI_MIN_POS_SAMPLES_BOOTSTRAP", "MIN_POS_SAMPLES_BOOTSTRAP"], 5),`
- `MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS`: `config.py:537` `env_int("MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS", 1000),`
- `MIN_SAMPLES_FOR_TRAIN`: `config.py:479` `env_int("MIN_SAMPLES_FOR_TRAIN", env_int("AI_MIN_TRAIN_SAMPLES", env_int("AI_TRAIN_MIN_SAMPLES", 500))),`
- `NAUTILUS_ACCOUNT_TYPE`: `config.py:406` `account_type_raw=os.getenv("NAUTILUS_ACCOUNT_TYPE", "usdt_future").strip(),`
- `NAUTILUS_CACHE_DB`: `oms/config.py:233` `cache_db_path=os.getenv("NAUTILUS_CACHE_DB", "/app/cache").strip(),`
- `NAUTILUS_ISOLATED_MARGIN`: `config.py:408` `isolated_margin=env_bool("NAUTILUS_ISOLATED_MARGIN", os.getenv("PUMP_ISOLATED_MARGIN", "1")),`
- `NAUTILUS_RECONCILIATION`: `oms/config.py:234` `reconciliation=env_bool("NAUTILUS_RECONCILIATION", "1"),`
- `NAUTILUS_RECONCILIATION_LOOKBACK_MINS`: `oms/config.py:200` `lookback_raw = env_int("NAUTILUS_RECONCILIATION_LOOKBACK_MINS", 0)`
- `NAUTILUS_STRATEGY_ID`: `oms/config.py:208` `or os.getenv("NAUTILUS_STRATEGY_ID")`
- `NAUTILUS_WORKING_TYPE`: `config.py:407` `working_type=os.getenv("NAUTILUS_WORKING_TYPE", os.getenv("PUMP_WORKING_TYPE", "MARK_PRICE")).strip().upper(),`
- `OI_CACHE_TTL_SEC`: `config.py:474` `oi_cache_ttl_sec = max(5, env_int("OI_CACHE_TTL_SEC", 45))`
- `OI_ENFORCE_STAGE`: `config.py:466` `oi_enforce_stage = os.getenv("OI_ENFORCE_STAGE", os.getenv("PUMP_OI_ENFORCE_STAGE", "arm")).strip().lower()`
- `OMS_EXIT_REPAIR_MIN_INTERVAL_SEC`: `oms/config.py:248` `exit_repair_min_interval_sec=max(1, env_int("OMS_EXIT_REPAIR_MIN_INTERVAL_SEC", 30)),`
- `OMS_EXIT_STATE_TTL_SEC`: `oms/config.py:249` `exit_state_ttl_sec=max(60, env_int("OMS_EXIT_STATE_TTL_SEC", 7 * 24 * 60 * 60)),`
- `OMS_GTD_MIN_AHEAD_SEC`: `oms/config.py:263` `gtd_min_ahead_sec=max(605, env_int("OMS_GTD_MIN_AHEAD_SEC", 610)),`
- `OMS_HEALTH_HOST`: `oms/config.py:268` `health_host=os.getenv("OMS_HEALTH_HOST", "0.0.0.0").strip() or "0.0.0.0",`
- `OMS_HEALTH_PORT`: `oms/config.py:269` `health_port=max(1, env_int("OMS_HEALTH_PORT", 8080)),`
- `OMS_MAX_REPAIR_PER_CYCLE`: `oms/config.py:247` `max_repair_per_cycle=max(1, env_int("OMS_MAX_REPAIR_PER_CYCLE", 20)),`
- `OMS_MODE`: `oms/config.py:196` `oms_mode = os.getenv("OMS_MODE", os.getenv("EXECUTOR_MODE", "nautilus_oms")).strip().lower()`
- `OMS_OPEN_CHECK_INTERVAL_SEC`: `oms/config.py:266` `open_check_interval_sec=max(0, env_int("OMS_OPEN_CHECK_INTERVAL_SEC", 0)),`
- `OMS_RECONCILE_INTERVAL_SEC`: `oms/config.py:244` `env_int_any(["OMS_RECONCILE_INTERVAL_SEC", "ARM_CHECK_INTERVAL_SEC"], 15),`
- `OMS_RECONCILE_INTERVAL_SEC`: `oms/config.py:252` `env_int_any(["OMS_RECONCILE_INTERVAL_SEC", "ARM_CHECK_INTERVAL_SEC"], 15),`
- `OMS_REPAIR_EXITS`: `oms/config.py:246` `repair_exits=env_bool("OMS_REPAIR_EXITS", os.getenv("EXIT_REPAIR_ENABLED", "1")),`
- `OMS_REPAIR_EXITS`: `oms/config.py:254` `exit_repair_enabled=env_bool("OMS_REPAIR_EXITS", os.getenv("EXIT_REPAIR_ENABLED", "1")),`
- `OMS_SNAPSHOT_ORDERS`: `oms/config.py:265` `snapshot_orders=env_bool("OMS_SNAPSHOT_ORDERS", "0"),`
- `OMS_STRATEGY_ID`: `oms/config.py:206` `os.getenv("OMS_STRATEGY_ID")`
- `OMS_SYMBOL_ALLOWLIST`: `oms/config.py:203` `allowlist_raw = os.getenv("OMS_SYMBOL_ALLOWLIST", os.getenv("PUMP_SYMBOL_ALLOWLIST", "")).strip()`
- `OMS_TTL_SEC`: `oms/config.py:264` `oms_ttl_sec=max(1, env_int_any(["OMS_TTL_SEC", "PUMP_ARM_TTL_SEC", "ARM_TTL_SEC"], 60)),`
- `OMS_USE_BRACKET_ENTRY`: `oms/config.py:261` `use_bracket_entry=env_bool("OMS_USE_BRACKET_ENTRY", "1"),`
- `OMS_USE_GTD`: `oms/config.py:262` `use_gtd=env_bool("OMS_USE_GTD", "1"),`
- `PGID`: `oms/main.py:44` `gid = int(os.getenv("PGID", "1000"))`
- `PRODUCER_DEBUG_SAMPLE_RATE`: `config.py:383` `producer_debug_sample_rate=max(0.0, min(1.0, env_float("PRODUCER_DEBUG_SAMPLE_RATE", 0.0))),`
- `PUID`: `oms/main.py:43` `uid = int(os.getenv("PUID", "1000"))`
- `PUMP_ARM_TTL_SEC`: `config.py:364` `arm_ttl_sec=env_int_any(["PUMP_ARM_TTL_SEC", "ARM_TTL_SEC"], 60),`
- `PUMP_ARM_TTL_SEC`: `oms/config.py:264` `oms_ttl_sec=max(1, env_int_any(["OMS_TTL_SEC", "PUMP_ARM_TTL_SEC", "ARM_TTL_SEC"], 60)),`
- `PUMP_CLEANUP_INTERVAL_SEC`: `config.py:377` `pump_cleanup_interval_sec=env_int("PUMP_CLEANUP_INTERVAL_SEC", 60),`
- `PUMP_COOLDOWN_MINUTES`: `config.py:327` `cooldown_minutes=env_int("PUMP_COOLDOWN_MINUTES", 60),`
- `PUMP_COOLDOWN_MINUTES`: `config.py:413` `cooldown_sec=env_int("EXECUTOR_COOLDOWN_SEC", env_int("PUMP_COOLDOWN_MINUTES", 60) * 60),`
- `PUMP_COOLDOWN_MINUTES`: `oms/config.py:258` `cooldown_sec=max(0, env_int("EXECUTOR_COOLDOWN_SEC", env_int("PUMP_COOLDOWN_MINUTES", 60) * 60)),`
- `PUMP_ENABLE_FUNDING_FILTER`: `config.py:340` `enable_funding_filter=env_bool("PUMP_ENABLE_FUNDING_FILTER", "1"),`
- `PUMP_ENABLE_OI_FILTER`: `config.py:345` `enable_oi_filter=env_bool("PUMP_ENABLE_OI_FILTER", "1"),`
- `PUMP_ENABLE_TP`: `config.py:332` `enable_tp=env_bool("PUMP_ENABLE_TP", "1"),`
- `PUMP_ENABLE_TRAILING`: `config.py:333` `enable_trailing=env_bool("PUMP_ENABLE_TRAILING", "1"),`
- `PUMP_ENTRY_BUFFER_PCT`: `config.py:366` `entry_buffer_pct=env_float_any(["PUMP_ENTRY_BUFFER_PCT", "ENTRY_BUFFER_PCT"], 0.05),`
- `PUMP_ENTRY_MAX_DISTANCE_PCT`: `config.py:373` `max_entry_distance_pct=env_float_any(["PUMP_ENTRY_MAX_DISTANCE_PCT", "MAX_ENTRY_DISTANCE_PCT"], 0.35),`
- `PUMP_EXCLUDE`: `config.py:321` `exclude_symbols={s.strip().upper() for s in os.getenv("PUMP_EXCLUDE", "").split(",") if s.strip()},`
- `PUMP_FUNDING_ABS_MAX`: `config.py:342` `funding_abs_max=env_float("PUMP_FUNDING_ABS_MAX", 0.01),`
- `PUMP_FUNDING_MAX_LONG`: `config.py:343` `funding_max_long=env_float("PUMP_FUNDING_MAX_LONG", 0.0025),`
- `PUMP_FUNDING_MIN_SHORT`: `config.py:344` `funding_min_short=env_float("PUMP_FUNDING_MIN_SHORT", -0.0025),`
- `PUMP_FUNDING_REFRESH_SEC`: `config.py:341` `funding_refresh_sec=env_int("PUMP_FUNDING_REFRESH_SEC", 60),`
- `PUMP_HTTP_TIMEOUT`: `config.py:322` `http_timeout=env_float("PUMP_HTTP_TIMEOUT", 15.0),`
- `PUMP_HTTP_TIMEOUT`: `config.py:547` `http_timeout=env_float("PUMP_HTTP_TIMEOUT", 15.0),`
- `PUMP_INTERVAL`: `config.py:317` `interval=os.getenv("PUMP_INTERVAL", "1m").strip(),`
- `PUMP_ISOLATED_MARGIN`: `config.py:331` `isolated_margin=env_bool("PUMP_ISOLATED_MARGIN", "1"),`
- `PUMP_ISOLATED_MARGIN`: `config.py:408` `isolated_margin=env_bool("NAUTILUS_ISOLATED_MARGIN", os.getenv("PUMP_ISOLATED_MARGIN", "1")),`
- `PUMP_KLINES_LIMIT`: `config.py:318` `klines_limit=env_int("PUMP_KLINES_LIMIT", 200),`
- `PUMP_LEVERAGE`: `config.py:330` `leverage=env_int("PUMP_LEVERAGE", 5),`
- `PUMP_MAX_OPEN_POSITIONS`: `config.py:326` `max_open_positions=env_int("PUMP_MAX_OPEN_POSITIONS", 1),`
- `PUMP_MAX_OPEN_POSITIONS`: `config.py:412` `max_open_positions=env_int("EXECUTOR_MAX_OPEN_POSITIONS", env_int("PUMP_MAX_OPEN_POSITIONS", 1)),`
- `PUMP_MAX_OPEN_POSITIONS`: `oms/config.py:257` `max_open_positions=env_int("EXECUTOR_MAX_OPEN_POSITIONS", env_int("PUMP_MAX_OPEN_POSITIONS", 1)),`
- `PUMP_MAX_SPREAD_BPS`: `config.py:301` `legacy_spread_bps = env_float("PUMP_MAX_SPREAD_BPS", 8.0)`
- `PUMP_MIN_ENTRY_NOTIONAL_USDT`: `config.py:329` `min_entry_notional_usdt=env_float_any(["PUMP_MIN_ENTRY_NOTIONAL_USDT", "MIN_ENTRY_NOTIONAL_USDT"], 100.0),`
- `PUMP_MIN_ENTRY_NOTIONAL_USDT`: `config.py:410` `min_entry_notional_usdt=env_float_any(["PUMP_MIN_ENTRY_NOTIONAL_USDT", "MIN_ENTRY_NOTIONAL_USDT"], 100.0),`
- `PUMP_MIN_ENTRY_NOTIONAL_USDT`: `oms/config.py:256` `min_entry_notional_usdt=env_float_any(["PUMP_MIN_ENTRY_NOTIONAL_USDT", "MIN_ENTRY_NOTIONAL_USDT"], 100.0),`
- `PUMP_MIN_OI_CHANGE_PCT`: `config.py:348` `oi_min_change_pct=env_float_any(["PUMP_MIN_OI_CHANGE_PCT", "PUMP_OI_MIN_CHANGE_PCT"], 3.0),`
- `PUMP_MIN_OI_NOTIONAL_USDT`: `config.py:351` `env_float_any(["PUMP_MIN_OI_NOTIONAL_USDT", "PUMP_OI_MIN_NOTIONAL_USDT"], 0.0),`
- `PUMP_MIN_OI_NOTIONAL_USDT`: `config.py:475` `oi_min_usdt = max(0.0, env_float_any(["MIN_OI_USDT", "PUMP_MIN_OI_NOTIONAL_USDT"], 0.0))`
- `PUMP_MIN_QUOTE_VOL_24H`: `config.py:320` `min_quote_vol_24h=env_float("PUMP_MIN_QUOTE_VOL_24H", 8_000_000.0),`
- `PUMP_OI_ALLOW_INSUFFICIENT`: `config.py:353` `oi_allow_insufficient=env_bool("PUMP_OI_ALLOW_INSUFFICIENT", "0"),`
- `PUMP_OI_ENFORCE_STAGE`: `config.py:298` `oi_enforce_stage = os.getenv("PUMP_OI_ENFORCE_STAGE", "arm").strip().lower()`
- `PUMP_OI_ENFORCE_STAGE`: `config.py:466` `oi_enforce_stage = os.getenv("OI_ENFORCE_STAGE", os.getenv("PUMP_OI_ENFORCE_STAGE", "arm")).strip().lower()`
- `PUMP_OI_MIN_CHANGE_PCT`: `config.py:348` `oi_min_change_pct=env_float_any(["PUMP_MIN_OI_CHANGE_PCT", "PUMP_OI_MIN_CHANGE_PCT"], 3.0),`
- `PUMP_OI_MIN_NOTIONAL_USDT`: `config.py:351` `env_float_any(["PUMP_MIN_OI_NOTIONAL_USDT", "PUMP_OI_MIN_NOTIONAL_USDT"], 0.0),`
- `PUMP_OI_REFRESH_SEC`: `config.py:346` `oi_refresh_sec=env_int("PUMP_OI_REFRESH_SEC", 60),`
- `PUMP_OI_WINDOW_MINUTES`: `config.py:347` `oi_window_minutes=env_int("PUMP_OI_WINDOW_MINUTES", 15),`
- `PUMP_RECENT_LOOKBACK`: `config.py:368` `pump_recent_lookback=env_int("PUMP_RECENT_LOOKBACK", 5),`
- `PUMP_REQUIRE_OI_ON_ARM`: `config.py:355` `require_oi_on_arm=env_bool("PUMP_REQUIRE_OI_ON_ARM", "1"),`
- `PUMP_REQUIRE_OI_ON_ARM`: `config.py:470` `os.getenv("REQUIRE_OI_ON_ARM", os.getenv("PUMP_REQUIRE_OI_ON_ARM", "0")),`
- `PUMP_SCORE_MIN_ARM`: `config.py:363` `score_min_arm=env_float_any(["PUMP_SCORE_MIN_ARM", "SCORE_MIN_ARM"], 0.75),`
- `PUMP_SKIP_RECENT_PCT`: `config.py:367` `pump_skip_recent_pct=env_float_any(["PUMP_SKIP_RECENT_PUMP_PCT", "PUMP_SKIP_RECENT_PCT"], 1.5),`
- `PUMP_SKIP_RECENT_PUMP_PCT`: `config.py:367` `pump_skip_recent_pct=env_float_any(["PUMP_SKIP_RECENT_PUMP_PCT", "PUMP_SKIP_RECENT_PCT"], 1.5),`
- `PUMP_SL_PCT`: `config.py:335` `sl_pct=env_float("PUMP_SL_PCT", 1.0),`
- `PUMP_STATE_PATH`: `config.py:375` `state_path=os.getenv("PUMP_STATE_PATH", "./pump_futures_state.json").strip(),`
- `PUMP_SYMBOL_ALLOWLIST`: `oms/config.py:203` `allowlist_raw = os.getenv("OMS_SYMBOL_ALLOWLIST", os.getenv("PUMP_SYMBOL_ALLOWLIST", "")).strip()`
- `PUMP_THR_BB_PCT_B_MIN`: `config.py:361` `thr_bb_pct_b_min=env_float("PUMP_THR_BB_PCT_B_MIN", 0.60),`
- `PUMP_THR_PRICE_POS_MIN`: `config.py:360` `thr_price_pos_min=env_float("PUMP_THR_PRICE_POS_MIN", 0.55),`
- `PUMP_THR_RET1_MAX_PCT`: `config.py:362` `thr_ret1_max_pct=env_float("PUMP_THR_RET1_MAX_PCT", 1.2),`
- `PUMP_THR_RSI_MAX`: `config.py:359` `thr_rsi_max=env_float("PUMP_THR_RSI_MAX", 78.0),`
- `PUMP_THR_RSI_MIN`: `config.py:358` `thr_rsi_min=env_float("PUMP_THR_RSI_MIN", 52.0),`
- `PUMP_THR_VOL_RATIO_ENTRY`: `config.py:357` `thr_vol_ratio_entry=env_float("PUMP_THR_VOL_RATIO_ENTRY", 2.5),`
- `PUMP_THR_VOL_RATIO_WATCH`: `config.py:356` `thr_vol_ratio_watch=env_float("PUMP_THR_VOL_RATIO_WATCH", 1.8),`
- `PUMP_TP_PCT`: `config.py:334` `tp_pct=env_float("PUMP_TP_PCT", 2.0),`
- `PUMP_TRAIL_ACTIVATE_PCT`: `config.py:337` `trail_activate_pct=env_float("PUMP_TRAIL_ACTIVATE_PCT", 0.8),`
- `PUMP_TRAIL_CALLBACK_RATE`: `config.py:338` `trail_callback_rate=env_float("PUMP_TRAIL_CALLBACK_RATE", 0.8),`
- `PUMP_TRIGGER_GAP_TICKS`: `config.py:411` `trigger_gap_ticks=max(1, env_int_any(["PUMP_TRIGGER_GAP_TICKS", "TRIGGER_GAP_TICKS"], 2)),`
- `PUMP_TRIGGER_GAP_TICKS`: `oms/config.py:255` `trigger_gap_ticks=max(1, env_int_any(["TRIGGER_GAP_TICKS", "PUMP_TRIGGER_GAP_TICKS"], 2)),`
- `PUMP_UNIVERSE_TOP_N`: `config.py:319` `universe_top_n=env_int("PUMP_UNIVERSE_TOP_N", 60),`
- `PUMP_USDT_NOTIONAL_PER_TRADE`: `config.py:328` `usdt_notional_per_trade=env_float("PUMP_USDT_NOTIONAL_PER_TRADE", 120.0),`
- `PUMP_WATCH_APPLY_VETO`: `config.py:370` `watch_apply_veto=env_bool("PUMP_WATCH_APPLY_VETO", "0"),`
- `PUMP_WORKING_TYPE`: `config.py:336` `working_type=os.getenv("PUMP_WORKING_TYPE", "MARK_PRICE").strip().upper(),`
- `PUMP_WORKING_TYPE`: `config.py:407` `working_type=os.getenv("NAUTILUS_WORKING_TYPE", os.getenv("PUMP_WORKING_TYPE", "MARK_PRICE")).strip().upper(),`
- `PUMP_WS_MAX_STREAMS_PER_CONN`: `config.py:325` `ws_max_streams_per_conn=env_int("PUMP_WS_MAX_STREAMS_PER_CONN", 40),`
- `PUMP_WS_RECONNECT_MAX`: `config.py:324` `ws_reconnect_max=env_float("PUMP_WS_RECONNECT_MAX", 30.0),`
- `PUMP_WS_RECONNECT_MIN`: `config.py:323` `ws_reconnect_min=env_float("PUMP_WS_RECONNECT_MIN", 1.0),`
- `REDIS_BRPOP_TIMEOUT_SEC`: `config.py:404` `brpop_timeout_sec=env_int("REDIS_BRPOP_TIMEOUT_SEC", 5),`
- `REDIS_BRPOP_TIMEOUT_SEC`: `config.py:548` `brpop_timeout_sec=max(1, env_int("REDIS_BRPOP_TIMEOUT_SEC", 5)),`
- `REDIS_BRPOP_TIMEOUT_SEC`: `oms/config.py:232` `brpop_timeout_sec=max(1, env_int("REDIS_BRPOP_TIMEOUT_SEC", 5)),`
- `REDIS_DLQ_KEY`: `config.py:399` `redis_dlq_key=os.getenv("REDIS_DLQ_KEY", "pump_hunter:dead_letters").strip(),`
- `REDIS_DLQ_KEY`: `oms/config.py:227` `redis_dlq_key=os.getenv("REDIS_DLQ_KEY", "pump_hunter:dead_letters").strip(),`
- `REDIS_PROCESSED_PREFIX`: `config.py:400` `processed_prefix=os.getenv("REDIS_PROCESSED_PREFIX", "processed:").strip(),`
- `REDIS_PROCESSED_PREFIX`: `oms/config.py:228` `processed_prefix=os.getenv("REDIS_PROCESSED_PREFIX", "processed:").strip(),`
- `REDIS_QUEUE_KEY`: `config.py:311` `redis_queue_key=os.getenv("REDIS_QUEUE_KEY", "pump_hunter:signals").strip(),`
- `REDIS_QUEUE_KEY`: `config.py:398` `redis_queue_key=os.getenv("REDIS_QUEUE_KEY", "pump_hunter:signals").strip(),`
- `REDIS_QUEUE_KEY`: `config.py:490` `redis_entry_queue_key=os.getenv("REDIS_QUEUE_KEY", "pump_hunter:signals").strip(),`
- `REDIS_QUEUE_KEY`: `oms/config.py:226` `redis_queue_key=os.getenv("REDIS_QUEUE_KEY", "pump_hunter:signals").strip(),`
- `REDIS_URL`: `config.py:310` `redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0").strip(),`
- `REDIS_URL`: `config.py:397` `redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0").strip(),`
- `REDIS_URL`: `config.py:488` `redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0").strip(),`
- `REDIS_URL`: `oms/config.py:225` `redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0").strip(),`
- `REDIS_WATCH_QUEUE_KEY`: `config.py:312` `redis_watch_queue_key=os.getenv("REDIS_WATCH_QUEUE_KEY", "pump_hunter:watch").strip(),`
- `REDIS_WATCH_QUEUE_KEY`: `config.py:489` `redis_watch_queue_key=os.getenv("REDIS_WATCH_QUEUE_KEY", "pump_hunter:watch").strip(),`
- `REQUIRE_OI_ON_ARM`: `config.py:470` `os.getenv("REQUIRE_OI_ON_ARM", os.getenv("PUMP_REQUIRE_OI_ON_ARM", "0")),`
- `SAFETY_CLOSE_ON_EXIT_FAIL`: `config.py:415` `safety_close_on_exit_fail=env_bool("SAFETY_CLOSE_ON_EXIT_FAIL", "0"),`
- `SCORE_MIN_ARM`: `config.py:363` `score_min_arm=env_float_any(["PUMP_SCORE_MIN_ARM", "SCORE_MIN_ARM"], 0.75),`
- `SHORT_EXTRA_SCORE`: `config.py:374` `short_extra_score=env_float("SHORT_EXTRA_SCORE", 0.10),`
- `SIGNAL_MODE`: `config.py:295` `signal_mode = os.getenv("SIGNAL_MODE", "arm").strip().lower()`
- `STATE_DIR_CHOWN`: `oms/main.py:40` `and os.getenv("STATE_DIR_CHOWN", "0").strip().lower() in {"1", "true", "yes", "on"}`
- `STRATEGY_ID`: `oms/config.py:207` `or os.getenv("STRATEGY_ID")`
- `TRADER_ID`: `oms/config.py:204` `trader_id = os.getenv("TRADER_ID", "PHF-001").strip() or "PHF-001"`
- `TRADE_JOURNAL_PATH`: `config.py:422` `trade_journal_path=os.getenv("TRADE_JOURNAL_PATH", "/app/state/trades.jsonl").strip(),`
- `TRADE_JOURNAL_PATH`: `oms/config.py:267` `trade_journal_path=os.getenv("TRADE_JOURNAL_PATH", "/app/state/trades.jsonl").strip(),`
- `TRAIN_MAX_NEG_TO_POS_RATIO`: `config.py:541` `train_max_neg_to_pos_ratio=max(1, env_int("TRAIN_MAX_NEG_TO_POS_RATIO", 20)),`
- `TRIGGER_GAP_TICKS`: `config.py:411` `trigger_gap_ticks=max(1, env_int_any(["PUMP_TRIGGER_GAP_TICKS", "TRIGGER_GAP_TICKS"], 2)),`
- `TRIGGER_GAP_TICKS`: `oms/config.py:255` `trigger_gap_ticks=max(1, env_int_any(["TRIGGER_GAP_TICKS", "PUMP_TRIGGER_GAP_TICKS"], 2)),`
- `WATCH_SCORE_MIN`: `config.py:380` `ai_watch_score_min=env_float_any(["WATCH_SCORE_MIN", "AI_WATCH_SCORE_MIN"], 0.70),`
- `WATCH_SCORE_MIN`: `config.py:436` `gk_watch_score_threshold = env_float_any(`
- `WATCH_SPREAD_MAX_BPS`: `config.py:302` `watch_spread_bps = env_float("WATCH_SPREAD_MAX_BPS", 30.0)`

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
ARM_CHECK_INTERVAL_SEC=15
ARM_HIGH_LOOKBACK=3  # shared
ARM_SCAN_INTERVAL_SEC=5
ARM_SPREAD_MAX_BPS=  # shared
ARM_TTL_SEC=60  # shared; alias_group:arm_ttl
BINANCE_API_KEY=CHANGEME  # shared
BINANCE_API_SECRET=CHANGEME  # shared
BINANCE_BASE_URL_HTTP=
BINANCE_FAPI_HTTP_BASE=  # shared
BINANCE_FUTURES_TESTNET_API_KEY=CHANGEME
BINANCE_FUTURES_TESTNET_API_SECRET=CHANGEME
DEBUG_ROUNDING=0
DRY_RUN=1  # shared
ENABLE_SHORTS=0  # shared
ENABLE_USER_STREAM=0  # shared
ENTRY_BUFFER_PCT=0.05  # shared; alias_group:entry_buffer_pct
EXECUTION_BACKEND=nautilus  # shared
EXECUTOR_COOLDOWN_SEC=
EXECUTOR_MAX_OPEN_POSITIONS=
EXECUTOR_MAX_RETRIES=3
EXECUTOR_MAX_TRADES_PER_DAY=20
EXECUTOR_MODE=nautilus_oms
EXECUTOR_RETRY_BACKOFF_SEC=1.5
EXEC_ENGINE=nautilus
EXIT_REPAIR_ENABLED=1  # alias_group:repair_exits
FUTURES_REST_BASE=  # shared
FUTURES_TESTNET=1  # shared
FUTURES_WS_BASE=  # shared
GK_BOOTSTRAP_PROB_THRESHOLD=0.9  # shared
GK_DEBUG_FORCE_ARM_ABOVE_PROB=  # shared
GK_ENFORCE_MIN_POS=30  # shared
GK_ENFORCE_MIN_SAMPLES=  # shared
GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY=1  # shared
GK_FORCE_PROB=  # shared
GK_PROB_THRESHOLD=  # shared; alias_group:prob_threshold
GK_STATS_KEY=pump_hunter:gk_stats  # shared
GK_WATCH_SCORE_THRESHOLD=0.7  # shared; alias_group:watch_score_threshold
IDEMPOTENCY_TTL_SEC=
KILL_SWITCH=1
LABEL_HORIZON_MIN=  # shared
LABEL_MAX_DD_PCT=0.8  # shared
LABEL_NEG_UP_PCT=0.4  # shared
LABEL_POS_UP_PCT=1.2  # shared
LABEL_TARGET_PCT=  # shared
MAX_ENTRY_DISTANCE_PCT=0.35  # shared; alias_group:max_entry_distance_pct
MIN_ENTRY_NOTIONAL_USDT=100.0  # shared; alias_group:min_entry_notional
MIN_OI_TO_VOL_RATIO=0.0  # shared
MIN_OI_USDT=0.0  # shared; alias_group:min_oi_notional
MIN_POS_FOR_TRAIN=  # shared
MIN_POS_SAMPLES_BOOTSTRAP=5  # shared
MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS=1000  # shared
MIN_SAMPLES_FOR_TRAIN=  # shared
NAUTILUS_ACCOUNT_TYPE=usdt_future
NAUTILUS_CACHE_DB=/app/cache
NAUTILUS_ISOLATED_MARGIN=
NAUTILUS_RECONCILIATION=1
NAUTILUS_RECONCILIATION_LOOKBACK_MINS=0
NAUTILUS_STRATEGY_ID=  # alias_group:strategy_id
NAUTILUS_WORKING_TYPE=
OI_CACHE_TTL_SEC=45  # shared
OI_ENFORCE_STAGE=  # shared; alias_group:oi_enforce_stage
OMS_EXIT_REPAIR_MIN_INTERVAL_SEC=30
OMS_EXIT_STATE_TTL_SEC=
OMS_GTD_MIN_AHEAD_SEC=610
OMS_HEALTH_HOST=0.0.0.0
OMS_HEALTH_PORT=8080
OMS_MAX_REPAIR_PER_CYCLE=20
OMS_MODE=
OMS_OPEN_CHECK_INTERVAL_SEC=0
OMS_RECONCILE_INTERVAL_SEC=15
OMS_REPAIR_EXITS=  # alias_group:repair_exits
OMS_SNAPSHOT_ORDERS=0
OMS_STRATEGY_ID=  # alias_group:strategy_id
OMS_SYMBOL_ALLOWLIST=
OMS_TTL_SEC=60
OMS_USE_BRACKET_ENTRY=1
OMS_USE_GTD=1
PGID=1000
PRODUCER_DEBUG_SAMPLE_RATE=0.0  # shared
PUID=1000
PUMP_ARM_TTL_SEC=60  # shared; alias_group:arm_ttl
PUMP_CLEANUP_INTERVAL_SEC=60  # shared
PUMP_COOLDOWN_MINUTES=60  # shared
PUMP_ENABLE_FUNDING_FILTER=1  # shared
PUMP_ENABLE_OI_FILTER=1  # shared
PUMP_ENABLE_TP=1  # shared
PUMP_ENABLE_TRAILING=1  # shared
PUMP_ENTRY_BUFFER_PCT=0.05  # shared; alias_group:entry_buffer_pct
PUMP_ENTRY_MAX_DISTANCE_PCT=0.35  # shared; alias_group:max_entry_distance_pct
PUMP_EXCLUDE=  # shared
PUMP_FUNDING_ABS_MAX=0.01  # shared
PUMP_FUNDING_MAX_LONG=0.0025  # shared
PUMP_FUNDING_MIN_SHORT=  # shared
PUMP_FUNDING_REFRESH_SEC=60  # shared
PUMP_HTTP_TIMEOUT=15.0  # shared
PUMP_INTERVAL=1m  # shared
PUMP_ISOLATED_MARGIN=1  # shared
PUMP_KLINES_LIMIT=200  # shared
PUMP_LEVERAGE=5  # shared
PUMP_MAX_OPEN_POSITIONS=1  # shared
PUMP_MAX_SPREAD_BPS=8.0  # shared
PUMP_MIN_ENTRY_NOTIONAL_USDT=100.0  # shared; alias_group:min_entry_notional
PUMP_MIN_OI_CHANGE_PCT=3.0  # shared
PUMP_MIN_OI_NOTIONAL_USDT=0.0  # shared; alias_group:min_oi_notional
PUMP_MIN_QUOTE_VOL_24H=8000000.0  # shared
PUMP_OI_ALLOW_INSUFFICIENT=0  # shared
PUMP_OI_ENFORCE_STAGE=arm  # shared; alias_group:oi_enforce_stage
PUMP_OI_MIN_CHANGE_PCT=3.0  # shared
PUMP_OI_MIN_NOTIONAL_USDT=0.0  # shared
PUMP_OI_REFRESH_SEC=60  # shared
PUMP_OI_WINDOW_MINUTES=15  # shared
PUMP_RECENT_LOOKBACK=5  # shared
PUMP_REQUIRE_OI_ON_ARM=1  # shared; alias_group:require_oi_on_arm
PUMP_SCORE_MIN_ARM=0.75  # shared
PUMP_SKIP_RECENT_PCT=1.5  # shared
PUMP_SKIP_RECENT_PUMP_PCT=1.5  # shared
PUMP_SL_PCT=1.0  # shared
PUMP_STATE_PATH=./pump_futures_state.json  # shared
PUMP_SYMBOL_ALLOWLIST=
PUMP_THR_BB_PCT_B_MIN=0.6  # shared
PUMP_THR_PRICE_POS_MIN=0.55  # shared
PUMP_THR_RET1_MAX_PCT=1.2  # shared
PUMP_THR_RSI_MAX=78.0  # shared
PUMP_THR_RSI_MIN=52.0  # shared
PUMP_THR_VOL_RATIO_ENTRY=2.5  # shared
PUMP_THR_VOL_RATIO_WATCH=1.8  # shared
PUMP_TP_PCT=2.0  # shared
PUMP_TRAIL_ACTIVATE_PCT=0.8  # shared
PUMP_TRAIL_CALLBACK_RATE=0.8  # shared
PUMP_TRIGGER_GAP_TICKS=2  # alias_group:trigger_gap_ticks
PUMP_UNIVERSE_TOP_N=60  # shared
PUMP_USDT_NOTIONAL_PER_TRADE=120.0  # shared
PUMP_WATCH_APPLY_VETO=0  # shared
PUMP_WORKING_TYPE=MARK_PRICE  # shared
PUMP_WS_MAX_STREAMS_PER_CONN=40  # shared
PUMP_WS_RECONNECT_MAX=30.0  # shared
PUMP_WS_RECONNECT_MIN=1.0  # shared
REDIS_BRPOP_TIMEOUT_SEC=5  # shared
REDIS_DLQ_KEY=pump_hunter:dead_letters
REDIS_PROCESSED_PREFIX=processed:
REDIS_QUEUE_KEY=pump_hunter:signals  # shared
REDIS_URL=redis://redis:6379/0  # shared
REDIS_WATCH_QUEUE_KEY=pump_hunter:watch  # shared
REQUIRE_OI_ON_ARM=  # shared; alias_group:require_oi_on_arm
SAFETY_CLOSE_ON_EXIT_FAIL=0
SCORE_MIN_ARM=0.75  # shared
SHORT_EXTRA_SCORE=0.1  # shared
SIGNAL_MODE=arm  # shared; alias_group:signal_mode
STATE_DIR_CHOWN=0
STRATEGY_ID=  # alias_group:strategy_id
TRADER_ID=PHF-001
TRADE_JOURNAL_PATH=/app/state/trades.jsonl
TRAIN_MAX_NEG_TO_POS_RATIO=20  # shared
TRIGGER_GAP_TICKS=2  # alias_group:trigger_gap_ticks
WATCH_SCORE_MIN=0.7  # shared; alias_group:watch_score_threshold
WATCH_SPREAD_MAX_BPS=30.0  # shared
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
- `ARM_HIGH_LOOKBACK`
- `ARM_SPREAD_MAX_BPS`
- `ARM_TTL_SEC`
- `BINANCE_API_KEY`
- `BINANCE_API_SECRET`
- `BINANCE_FAPI_HTTP_BASE`
- `DRY_RUN`
- `ENABLE_SHORTS`
- `ENABLE_USER_STREAM`
- `ENTRY_BUFFER_PCT`
- `EXECUTION_BACKEND`
- `FUTURES_REST_BASE`
- `FUTURES_TESTNET`
- `FUTURES_WS_BASE`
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
- `MAX_ENTRY_DISTANCE_PCT`
- `MIN_ENTRY_NOTIONAL_USDT`
- `MIN_OI_TO_VOL_RATIO`
- `MIN_OI_USDT`
- `MIN_POS_FOR_TRAIN`
- `MIN_POS_SAMPLES_BOOTSTRAP`
- `MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS`
- `MIN_SAMPLES_FOR_TRAIN`
- `OI_CACHE_TTL_SEC`
- `OI_ENFORCE_STAGE`
- `PRODUCER_DEBUG_SAMPLE_RATE`
- `PUMP_ARM_TTL_SEC`
- `PUMP_CLEANUP_INTERVAL_SEC`
- `PUMP_COOLDOWN_MINUTES`
- `PUMP_ENABLE_FUNDING_FILTER`
- `PUMP_ENABLE_OI_FILTER`
- `PUMP_ENABLE_TP`
- `PUMP_ENABLE_TRAILING`
- `PUMP_ENTRY_BUFFER_PCT`
- `PUMP_ENTRY_MAX_DISTANCE_PCT`
- `PUMP_EXCLUDE`
- `PUMP_FUNDING_ABS_MAX`
- `PUMP_FUNDING_MAX_LONG`
- `PUMP_FUNDING_MIN_SHORT`
- `PUMP_FUNDING_REFRESH_SEC`
- `PUMP_HTTP_TIMEOUT`
- `PUMP_INTERVAL`
- `PUMP_ISOLATED_MARGIN`
- `PUMP_KLINES_LIMIT`
- `PUMP_LEVERAGE`
- `PUMP_MAX_OPEN_POSITIONS`
- `PUMP_MAX_SPREAD_BPS`
- `PUMP_MIN_ENTRY_NOTIONAL_USDT`
- `PUMP_MIN_OI_CHANGE_PCT`
- `PUMP_MIN_OI_NOTIONAL_USDT`
- `PUMP_MIN_QUOTE_VOL_24H`
- `PUMP_OI_ALLOW_INSUFFICIENT`
- `PUMP_OI_ENFORCE_STAGE`
- `PUMP_OI_MIN_CHANGE_PCT`
- `PUMP_OI_MIN_NOTIONAL_USDT`
- `PUMP_OI_REFRESH_SEC`
- `PUMP_OI_WINDOW_MINUTES`
- `PUMP_RECENT_LOOKBACK`
- `PUMP_REQUIRE_OI_ON_ARM`
- `PUMP_SCORE_MIN_ARM`
- `PUMP_SKIP_RECENT_PCT`
- `PUMP_SKIP_RECENT_PUMP_PCT`
- `PUMP_SL_PCT`
- `PUMP_STATE_PATH`
- `PUMP_THR_BB_PCT_B_MIN`
- `PUMP_THR_PRICE_POS_MIN`
- `PUMP_THR_RET1_MAX_PCT`
- `PUMP_THR_RSI_MAX`
- `PUMP_THR_RSI_MIN`
- `PUMP_THR_VOL_RATIO_ENTRY`
- `PUMP_THR_VOL_RATIO_WATCH`
- `PUMP_TP_PCT`
- `PUMP_TRAIL_ACTIVATE_PCT`
- `PUMP_TRAIL_CALLBACK_RATE`
- `PUMP_UNIVERSE_TOP_N`
- `PUMP_USDT_NOTIONAL_PER_TRADE`
- `PUMP_WATCH_APPLY_VETO`
- `PUMP_WORKING_TYPE`
- `PUMP_WS_MAX_STREAMS_PER_CONN`
- `PUMP_WS_RECONNECT_MAX`
- `PUMP_WS_RECONNECT_MIN`
- `REDIS_BRPOP_TIMEOUT_SEC`
- `REDIS_QUEUE_KEY`
- `REDIS_URL`
- `REDIS_WATCH_QUEUE_KEY`
- `REQUIRE_OI_ON_ARM`
- `SCORE_MIN_ARM`
- `SHORT_EXTRA_SCORE`
- `SIGNAL_MODE`
- `TRAIN_MAX_NEG_TO_POS_RATIO`
- `WATCH_SCORE_MIN`
- `WATCH_SPREAD_MAX_BPS`
