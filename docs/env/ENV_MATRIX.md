# Environment Matrix

| ENV var | services | required? | secret? | default | alias_group | aliases | notes |
|---|---|---|---|---|---|---|---|
| AI_ARM_SCORE_FALLBACK | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | 0.78 |  |  |  |
| AI_BOOTSTRAP_LABELS_PER_START | ai_gatekeeper, nautilus_oms | no | no | 200 |  |  |  |
| AI_BOOTSTRAP_MODE | ai_gatekeeper, nautilus_oms | no | no | 1 |  |  | missing_in_compose:ai_gatekeeper,nautilus_oms |
| AI_DATA_PATH | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | /app/state/pump_ai.sqlite |  |  |  |
| AI_ENFORCE | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | 1 |  |  |  |
| AI_GATEKEEPER_ENABLED | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | 1 |  |  |  |
| AI_LABEL_LOOKBACK_DAYS | ai_gatekeeper, nautilus_oms | no | no | 3 |  |  |  |
| AI_LABEL_MAX_PER_MIN | ai_gatekeeper, nautilus_oms | no | no | 30 |  |  |  |
| AI_LABEL_SCAN_LIMIT | ai_gatekeeper, nautilus_oms | no | no | 500 |  |  |  |
| AI_MAX_DD_BEFORE_PUMP_PCT | ai_gatekeeper, nautilus_oms | no | no | 1.0 |  |  |  |
| AI_MIN_POS_SAMPLES | ai_gatekeeper, nautilus_oms | no | no | 30 |  |  |  |
| AI_MIN_POS_SAMPLES_BOOTSTRAP | ai_gatekeeper, nautilus_oms | no | no | 5 |  |  | missing_in_compose:ai_gatekeeper,nautilus_oms |
| AI_MIN_PUMP_PROB_ARM | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | 0.85 | prob_threshold | GK_PROB_THRESHOLD |  |
| AI_MIN_TRAIN_SAMPLES | ai_gatekeeper, nautilus_oms | no | no |  |  |  | missing_in_compose:ai_gatekeeper,nautilus_oms |
| AI_MODEL_PATH | ai_gatekeeper, nautilus_oms | no | no | /app/models/current/model.pkl |  |  |  |
| AI_MODEL_VERSION_PATH | ai_gatekeeper, nautilus_oms | no | no | /app/models/current/version.json |  |  |  |
| AI_PUMP_HORIZON_MIN | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | 10 |  |  | missing_in_compose:pump_hunter_producer |
| AI_PUMP_TARGET_PCT | ai_gatekeeper, nautilus_oms | no | no | 3.0 |  |  |  |
| AI_TRAIN_DAILY_UTC_HOUR | ai_gatekeeper, nautilus_oms | no | no | 0 |  |  |  |
| AI_TRAIN_EVERY_N_NEW_LABELS | ai_gatekeeper, nautilus_oms | no | no | 200 |  |  |  |
| AI_TRAIN_MIN_SAMPLES | ai_gatekeeper, nautilus_oms | no | no | 500 |  |  |  |
| AI_WATCH_SCORE_MIN | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | 0.7 | watch_score_threshold | GK_WATCH_SCORE_THRESHOLD, WATCH_SCORE_MIN |  |
| ALLOW_OI_UNKNOWN_ON_ARM | ai_gatekeeper, nautilus_oms | no | no | 1 |  |  |  |
| ARM_CHECK_INTERVAL_SEC | nautilus_oms | no | no | 15 |  |  |  |
| ARM_HIGH_LOOKBACK | nautilus_oms, pump_hunter_producer | no | no | 3 |  |  |  |
| ARM_SCAN_INTERVAL_SEC | nautilus_oms | no | no | 5 |  |  |  |
| ARM_SPREAD_MAX_BPS | nautilus_oms, pump_hunter_producer | no | no |  |  |  | missing_in_compose:nautilus_oms,pump_hunter_producer |
| ARM_TTL_SEC | nautilus_oms, pump_hunter_producer | no | no | 60 | arm_ttl | PUMP_ARM_TTL_SEC |  |
| BINANCE_API_KEY | ai_gatekeeper, nautilus_oms, pump_hunter_producer | yes | yes |  |  |  |  |
| BINANCE_API_SECRET | ai_gatekeeper, nautilus_oms, pump_hunter_producer | yes | yes |  |  |  |  |
| BINANCE_BASE_URL_HTTP | nautilus_oms | no | no |  |  |  | missing_in_compose:nautilus_oms |
| BINANCE_FAPI_HTTP_BASE | ai_gatekeeper, nautilus_oms | no | no |  |  |  | missing_in_compose:ai_gatekeeper,nautilus_oms |
| BINANCE_FUTURES_TESTNET_API_KEY | ai_gatekeeper, nautilus_oms, pump_hunter_producer | yes | yes |  |  |  |  |
| BINANCE_FUTURES_TESTNET_API_SECRET | ai_gatekeeper, nautilus_oms, pump_hunter_producer | yes | yes |  |  |  |  |
| DEBUG_ROUNDING | nautilus_oms | no | no | 0 |  |  |  |
| DRY_RUN | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | 1 |  |  |  |
| ENABLE_SHORTS | nautilus_oms, pump_hunter_producer | no | no | 0 |  |  |  |
| ENABLE_USER_STREAM | nautilus_oms, pump_hunter_producer | no | no | 0 |  |  |  |
| ENTRY_BUFFER_PCT | nautilus_oms, pump_hunter_producer | no | no | 0.05 | entry_buffer_pct | PUMP_ENTRY_BUFFER_PCT |  |
| EXECUTION_BACKEND | nautilus_oms, pump_hunter_producer | no | no | nautilus |  |  |  |
| EXECUTOR_COOLDOWN_SEC | nautilus_oms | no | no |  |  |  | missing_in_compose:nautilus_oms |
| EXECUTOR_MAX_OPEN_POSITIONS | nautilus_oms | no | no |  |  |  | missing_in_compose:nautilus_oms |
| EXECUTOR_MAX_RETRIES | nautilus_oms | no | no | 3 |  |  |  |
| EXECUTOR_MAX_TRADES_PER_DAY | nautilus_oms | no | no | 20 |  |  |  |
| EXECUTOR_MODE | nautilus_oms | no | no | nautilus_oms |  |  |  |
| EXECUTOR_RETRY_BACKOFF_SEC | nautilus_oms | no | no | 1.5 |  |  |  |
| EXEC_ENGINE | nautilus_oms | no | no | nautilus |  |  |  |
| EXIT_REPAIR_ENABLED | nautilus_oms | no | no | 1 | repair_exits | OMS_REPAIR_EXITS |  |
| FUTURES_REST_BASE | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no |  |  |  | missing_in_compose:ai_gatekeeper,nautilus_oms,pump_hunter_producer |
| FUTURES_TESTNET | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | 1 |  |  |  |
| FUTURES_WS_BASE | nautilus_oms, pump_hunter_producer | no | no |  |  |  | missing_in_compose:nautilus_oms,pump_hunter_producer |
| GK_BOOTSTRAP_PROB_THRESHOLD | ai_gatekeeper, nautilus_oms | no | no | 0.9 |  |  | missing_in_compose:ai_gatekeeper,nautilus_oms |
| GK_DEBUG_FORCE_ARM_ABOVE_PROB | ai_gatekeeper, nautilus_oms | no | no |  |  |  | missing_in_compose:ai_gatekeeper,nautilus_oms |
| GK_ENFORCE_MIN_POS | ai_gatekeeper, nautilus_oms | no | no | 30 |  |  |  |
| GK_ENFORCE_MIN_SAMPLES | ai_gatekeeper, nautilus_oms | no | no |  |  |  | missing_in_compose:ai_gatekeeper,nautilus_oms |
| GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY | ai_gatekeeper, nautilus_oms | no | no | 1 |  |  |  |
| GK_FORCE_PROB | ai_gatekeeper, nautilus_oms | no | no |  |  |  | missing_in_compose:ai_gatekeeper,nautilus_oms |
| GK_PROB_THRESHOLD | ai_gatekeeper, nautilus_oms | no | no |  | prob_threshold | AI_MIN_PUMP_PROB_ARM | missing_in_compose:ai_gatekeeper,nautilus_oms |
| GK_STATS_KEY | ai_gatekeeper, nautilus_oms | no | no | pump_hunter:gk_stats |  |  |  |
| GK_WATCH_SCORE_THRESHOLD | ai_gatekeeper, nautilus_oms | no | no | 0.7 | watch_score_threshold | AI_WATCH_SCORE_MIN, WATCH_SCORE_MIN |  |
| IDEMPOTENCY_TTL_SEC | nautilus_oms | no | no |  |  |  | missing_in_compose:nautilus_oms |
| KILL_SWITCH | nautilus_oms | no | no | 1 |  |  |  |
| LABEL_HORIZON_MIN | ai_gatekeeper, nautilus_oms | no | no |  |  |  | missing_in_compose:ai_gatekeeper,nautilus_oms |
| LABEL_MAX_DD_PCT | ai_gatekeeper, nautilus_oms | no | no | 0.8 |  |  |  |
| LABEL_NEG_UP_PCT | ai_gatekeeper, nautilus_oms | no | no | 0.4 |  |  |  |
| LABEL_POS_UP_PCT | ai_gatekeeper, nautilus_oms | no | no | 1.2 |  |  |  |
| LABEL_TARGET_PCT | ai_gatekeeper, nautilus_oms | no | no |  |  |  | missing_in_compose:ai_gatekeeper,nautilus_oms |
| MAX_ENTRY_DISTANCE_PCT | nautilus_oms, pump_hunter_producer | no | no | 0.35 | max_entry_distance_pct | PUMP_ENTRY_MAX_DISTANCE_PCT |  |
| MIN_ENTRY_NOTIONAL_USDT | nautilus_oms, pump_hunter_producer | no | no | 100.0 | min_entry_notional | PUMP_MIN_ENTRY_NOTIONAL_USDT |  |
| MIN_OI_TO_VOL_RATIO | ai_gatekeeper, nautilus_oms | no | no | 0.0 |  |  |  |
| MIN_OI_USDT | ai_gatekeeper, nautilus_oms | no | no | 0.0 | min_oi_notional | PUMP_MIN_OI_NOTIONAL_USDT |  |
| MIN_POS_FOR_TRAIN | ai_gatekeeper, nautilus_oms | no | no |  |  |  | missing_in_compose:ai_gatekeeper,nautilus_oms |
| MIN_POS_SAMPLES_BOOTSTRAP | ai_gatekeeper, nautilus_oms | no | no | 5 |  |  |  |
| MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS | ai_gatekeeper, nautilus_oms | no | no | 1000 |  |  |  |
| MIN_SAMPLES_FOR_TRAIN | ai_gatekeeper, nautilus_oms | no | no |  |  |  | missing_in_compose:ai_gatekeeper,nautilus_oms |
| NAUTILUS_ACCOUNT_TYPE | nautilus_oms | no | no | usdt_future |  |  |  |
| NAUTILUS_CACHE_DB | nautilus_oms | no | no | /app/cache |  |  |  |
| NAUTILUS_ISOLATED_MARGIN | nautilus_oms | no | no |  |  |  | missing_in_compose:nautilus_oms |
| NAUTILUS_RECONCILIATION | nautilus_oms | no | no | 1 |  |  |  |
| NAUTILUS_RECONCILIATION_LOOKBACK_MINS | nautilus_oms | no | no | 0 |  |  |  |
| NAUTILUS_STRATEGY_ID | nautilus_oms | no | no |  | strategy_id | OMS_STRATEGY_ID, STRATEGY_ID | missing_in_compose:nautilus_oms |
| NAUTILUS_WORKING_TYPE | nautilus_oms | no | no |  |  |  | missing_in_compose:nautilus_oms |
| OI_CACHE_TTL_SEC | ai_gatekeeper, nautilus_oms | no | no | 45 |  |  |  |
| OI_ENFORCE_STAGE | ai_gatekeeper, nautilus_oms | no | no |  | oi_enforce_stage | PUMP_OI_ENFORCE_STAGE | missing_in_compose:ai_gatekeeper,nautilus_oms |
| OMS_EXIT_REPAIR_MIN_INTERVAL_SEC | nautilus_oms | no | no | 30 |  |  | missing_in_compose:nautilus_oms |
| OMS_EXIT_STATE_TTL_SEC | nautilus_oms | no | no |  |  |  | missing_in_compose:nautilus_oms |
| OMS_GTD_MIN_AHEAD_SEC | nautilus_oms | no | no | 610 |  |  |  |
| OMS_HEALTH_HOST | nautilus_oms | no | no | 0.0.0.0 |  |  |  |
| OMS_HEALTH_PORT | nautilus_oms | no | no | 8080 |  |  |  |
| OMS_MAX_REPAIR_PER_CYCLE | nautilus_oms | no | no | 20 |  |  |  |
| OMS_MODE | nautilus_oms | no | no |  |  |  |  |
| OMS_OPEN_CHECK_INTERVAL_SEC | nautilus_oms | no | no | 0 |  |  | missing_in_compose:nautilus_oms |
| OMS_RECONCILE_INTERVAL_SEC | nautilus_oms | no | no | 15 |  |  |  |
| OMS_REPAIR_EXITS | nautilus_oms | no | no |  | repair_exits | EXIT_REPAIR_ENABLED | missing_in_compose:nautilus_oms |
| OMS_SNAPSHOT_ORDERS | nautilus_oms | no | no | 0 |  |  | missing_in_compose:nautilus_oms |
| OMS_STRATEGY_ID | nautilus_oms | no | no |  | strategy_id | NAUTILUS_STRATEGY_ID, STRATEGY_ID | missing_in_compose:nautilus_oms |
| OMS_SYMBOL_ALLOWLIST | nautilus_oms | no | no |  |  |  | missing_in_compose:nautilus_oms |
| OMS_TTL_SEC | nautilus_oms | no | no | 60 |  |  |  |
| OMS_USE_BRACKET_ENTRY | nautilus_oms | no | no | 1 |  |  |  |
| OMS_USE_GTD | nautilus_oms | no | no | 1 |  |  |  |
| PGID | nautilus_oms | no | no | 1000 |  |  |  |
| PRODUCER_DEBUG_SAMPLE_RATE | nautilus_oms, pump_hunter_producer | no | no | 0.0 |  |  |  |
| PUID | nautilus_oms | no | no | 1000 |  |  |  |
| PUMP_ARM_TTL_SEC | nautilus_oms, pump_hunter_producer | no | no | 60 | arm_ttl | ARM_TTL_SEC |  |
| PUMP_CLEANUP_INTERVAL_SEC | nautilus_oms, pump_hunter_producer | no | no | 60 |  |  |  |
| PUMP_COOLDOWN_MINUTES | nautilus_oms, pump_hunter_producer | no | no | 60 |  |  |  |
| PUMP_ENABLE_FUNDING_FILTER | nautilus_oms, pump_hunter_producer | no | no | 1 |  |  |  |
| PUMP_ENABLE_OI_FILTER | nautilus_oms, pump_hunter_producer | no | no | 1 |  |  |  |
| PUMP_ENABLE_TP | nautilus_oms, pump_hunter_producer | no | no | 1 |  |  |  |
| PUMP_ENABLE_TRAILING | nautilus_oms, pump_hunter_producer | no | no | 1 |  |  |  |
| PUMP_ENTRY_BUFFER_PCT | nautilus_oms, pump_hunter_producer | no | no | 0.05 | entry_buffer_pct | ENTRY_BUFFER_PCT |  |
| PUMP_ENTRY_MAX_DISTANCE_PCT | nautilus_oms, pump_hunter_producer | no | no | 0.35 | max_entry_distance_pct | MAX_ENTRY_DISTANCE_PCT |  |
| PUMP_EXCLUDE | nautilus_oms, pump_hunter_producer | no | no |  |  |  | missing_in_compose:nautilus_oms,pump_hunter_producer |
| PUMP_FUNDING_ABS_MAX | nautilus_oms, pump_hunter_producer | no | no | 0.01 |  |  |  |
| PUMP_FUNDING_MAX_LONG | nautilus_oms, pump_hunter_producer | no | no | 0.0025 |  |  |  |
| PUMP_FUNDING_MIN_SHORT | nautilus_oms, pump_hunter_producer | no | no |  |  |  | missing_in_compose:nautilus_oms,pump_hunter_producer |
| PUMP_FUNDING_REFRESH_SEC | nautilus_oms, pump_hunter_producer | no | no | 60 |  |  |  |
| PUMP_HTTP_TIMEOUT | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | 15.0 |  |  |  |
| PUMP_INTERVAL | nautilus_oms, pump_hunter_producer | no | no | 1m |  |  |  |
| PUMP_ISOLATED_MARGIN | nautilus_oms, pump_hunter_producer | no | no | 1 |  |  |  |
| PUMP_KLINES_LIMIT | nautilus_oms, pump_hunter_producer | no | no | 200 |  |  |  |
| PUMP_LEVERAGE | nautilus_oms, pump_hunter_producer | no | no | 5 |  |  |  |
| PUMP_MAX_OPEN_POSITIONS | nautilus_oms, pump_hunter_producer | no | no | 1 |  |  |  |
| PUMP_MAX_SPREAD_BPS | nautilus_oms, pump_hunter_producer | no | no | 8.0 |  |  |  |
| PUMP_MIN_ENTRY_NOTIONAL_USDT | nautilus_oms, pump_hunter_producer | no | no | 100.0 | min_entry_notional | MIN_ENTRY_NOTIONAL_USDT |  |
| PUMP_MIN_OI_CHANGE_PCT | nautilus_oms, pump_hunter_producer | no | no | 3.0 |  |  |  |
| PUMP_MIN_OI_NOTIONAL_USDT | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | 0.0 | min_oi_notional | MIN_OI_USDT |  |
| PUMP_MIN_QUOTE_VOL_24H | nautilus_oms, pump_hunter_producer | no | no | 8000000.0 |  |  |  |
| PUMP_OI_ALLOW_INSUFFICIENT | nautilus_oms, pump_hunter_producer | no | no | 0 |  |  |  |
| PUMP_OI_ENFORCE_STAGE | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | arm | oi_enforce_stage | OI_ENFORCE_STAGE |  |
| PUMP_OI_MIN_CHANGE_PCT | nautilus_oms, pump_hunter_producer | no | no | 3.0 |  |  |  |
| PUMP_OI_MIN_NOTIONAL_USDT | nautilus_oms, pump_hunter_producer | no | no | 0.0 |  |  |  |
| PUMP_OI_REFRESH_SEC | nautilus_oms, pump_hunter_producer | no | no | 60 |  |  |  |
| PUMP_OI_WINDOW_MINUTES | nautilus_oms, pump_hunter_producer | no | no | 15 |  |  |  |
| PUMP_RECENT_LOOKBACK | nautilus_oms, pump_hunter_producer | no | no | 5 |  |  |  |
| PUMP_REQUIRE_OI_ON_ARM | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | mixed | require_oi_on_arm | REQUIRE_OI_ON_ARM |  |
| PUMP_SCORE_MIN_ARM | nautilus_oms, pump_hunter_producer | no | no | 0.75 |  |  |  |
| PUMP_SKIP_RECENT_PCT | nautilus_oms, pump_hunter_producer | no | no | 1.5 |  |  |  |
| PUMP_SKIP_RECENT_PUMP_PCT | nautilus_oms, pump_hunter_producer | no | no | 1.5 |  |  |  |
| PUMP_SL_PCT | nautilus_oms, pump_hunter_producer | no | no | 1.0 |  |  |  |
| PUMP_STATE_PATH | nautilus_oms, pump_hunter_producer | no | no | ./pump_futures_state.json |  |  |  |
| PUMP_SYMBOL_ALLOWLIST | nautilus_oms | no | no |  |  |  | missing_in_compose:nautilus_oms |
| PUMP_THR_BB_PCT_B_MIN | nautilus_oms, pump_hunter_producer | no | no | 0.6 |  |  |  |
| PUMP_THR_PRICE_POS_MIN | nautilus_oms, pump_hunter_producer | no | no | 0.55 |  |  |  |
| PUMP_THR_RET1_MAX_PCT | nautilus_oms, pump_hunter_producer | no | no | 1.2 |  |  |  |
| PUMP_THR_RSI_MAX | nautilus_oms, pump_hunter_producer | no | no | 78.0 |  |  |  |
| PUMP_THR_RSI_MIN | nautilus_oms, pump_hunter_producer | no | no | 52.0 |  |  |  |
| PUMP_THR_VOL_RATIO_ENTRY | nautilus_oms, pump_hunter_producer | no | no | 2.5 |  |  |  |
| PUMP_THR_VOL_RATIO_WATCH | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | 1.8 |  |  |  |
| PUMP_TP_PCT | nautilus_oms, pump_hunter_producer | no | no | 2.0 |  |  |  |
| PUMP_TRAIL_ACTIVATE_PCT | nautilus_oms, pump_hunter_producer | no | no | 0.8 |  |  |  |
| PUMP_TRAIL_CALLBACK_RATE | nautilus_oms, pump_hunter_producer | no | no | 0.8 |  |  |  |
| PUMP_TRIGGER_GAP_TICKS | nautilus_oms | no | no | 2 | trigger_gap_ticks | TRIGGER_GAP_TICKS |  |
| PUMP_UNIVERSE_TOP_N | nautilus_oms, pump_hunter_producer | no | no | 60 |  |  |  |
| PUMP_USDT_NOTIONAL_PER_TRADE | nautilus_oms, pump_hunter_producer | no | no | 120.0 |  |  |  |
| PUMP_WATCH_APPLY_VETO | nautilus_oms, pump_hunter_producer | no | no | 0 |  |  |  |
| PUMP_WORKING_TYPE | nautilus_oms, pump_hunter_producer | no | no | MARK_PRICE |  |  |  |
| PUMP_WS_MAX_STREAMS_PER_CONN | nautilus_oms, pump_hunter_producer | no | no | 40 |  |  |  |
| PUMP_WS_RECONNECT_MAX | nautilus_oms, pump_hunter_producer | no | no | 30.0 |  |  |  |
| PUMP_WS_RECONNECT_MIN | nautilus_oms, pump_hunter_producer | no | no | 1.0 |  |  |  |
| REDIS_BRPOP_TIMEOUT_SEC | ai_gatekeeper, nautilus_oms | no | no | 5 |  |  |  |
| REDIS_DLQ_KEY | nautilus_oms | no | no | pump_hunter:dead_letters |  |  |  |
| REDIS_PROCESSED_PREFIX | nautilus_oms | no | no | processed: |  |  |  |
| REDIS_QUEUE_KEY | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | pump_hunter:signals |  |  |  |
| REDIS_URL | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | redis://redis:6379/0 |  |  |  |
| REDIS_WATCH_QUEUE_KEY | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | pump_hunter:watch |  |  |  |
| REQUIRE_OI_ON_ARM | ai_gatekeeper, nautilus_oms | no | no |  | require_oi_on_arm | PUMP_REQUIRE_OI_ON_ARM | missing_in_compose:ai_gatekeeper,nautilus_oms |
| SAFETY_CLOSE_ON_EXIT_FAIL | nautilus_oms | no | no | 0 |  |  |  |
| SCORE_MIN_ARM | nautilus_oms, pump_hunter_producer | no | no | 0.75 |  |  |  |
| SHORT_EXTRA_SCORE | nautilus_oms, pump_hunter_producer | no | no | 0.1 |  |  |  |
| SIGNAL_MODE | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | mixed | signal_mode |  |  |
| STATE_DIR_CHOWN | nautilus_oms | no | no | 0 |  |  |  |
| STRATEGY_ID | nautilus_oms | no | no |  | strategy_id | NAUTILUS_STRATEGY_ID, OMS_STRATEGY_ID | missing_in_compose:nautilus_oms |
| TRADER_ID | nautilus_oms | no | no | PHF-001 |  |  |  |
| TRADE_JOURNAL_PATH | nautilus_oms | no | no | /app/state/trades.jsonl |  |  |  |
| TRAIN_MAX_NEG_TO_POS_RATIO | ai_gatekeeper, nautilus_oms | no | no | 20 |  |  |  |
| TRIGGER_GAP_TICKS | nautilus_oms | no | no | 2 | trigger_gap_ticks | PUMP_TRIGGER_GAP_TICKS |  |
| WATCH_SCORE_MIN | ai_gatekeeper, nautilus_oms, pump_hunter_producer | no | no | 0.7 | watch_score_threshold | AI_WATCH_SCORE_MIN, GK_WATCH_SCORE_THRESHOLD |  |
| WATCH_SPREAD_MAX_BPS | nautilus_oms, pump_hunter_producer | no | no | 30.0 |  |  |  |
