# pump_hunter_producer

Streams market data, applies filters/scoring, and publishes watch/entry candidates.

Scan mode: `build_context`
Scan root: `/home/mina/projects/pump`

## Required vars
- `BINANCE_API_KEY` required=yes compose=yes code=True default=
- `BINANCE_API_SECRET` required=yes compose=yes code=True default=
- `BINANCE_FUTURES_TESTNET_API_KEY` required=yes compose=yes code=False default=<none>
- `BINANCE_FUTURES_TESTNET_API_SECRET` required=yes compose=yes code=False default=<none>

## Optional vars
- `AI_ARM_SCORE_FALLBACK` required=no compose=yes code=True default=0.78
- `AI_DATA_PATH` required=no compose=yes code=True default=/app/state/pump_ai.sqlite
- `AI_ENFORCE` required=no compose=yes code=True default=1
- `AI_GATEKEEPER_ENABLED` required=no compose=yes code=True default=1
- `AI_MIN_PUMP_PROB_ARM` required=no compose=yes code=True default=0.85 alias_group=prob_threshold aliases=`GK_PROB_THRESHOLD`
- `AI_PUMP_HORIZON_MIN` required=no compose=no code=True default=<none>
- `AI_WATCH_SCORE_MIN` required=no compose=yes code=True default=0.7 alias_group=watch_score_threshold aliases=`GK_WATCH_SCORE_THRESHOLD`, `WATCH_SCORE_MIN`
- `ARM_HIGH_LOOKBACK` required=no compose=yes code=True default=3
- `ARM_SPREAD_MAX_BPS` required=no compose=no code=True default=<none>
- `ARM_TTL_SEC` required=no compose=yes code=True default=60 alias_group=arm_ttl aliases=`PUMP_ARM_TTL_SEC`
- `DRY_RUN` required=no compose=yes code=True default=1
- `ENABLE_SHORTS` required=no compose=yes code=True default=0
- `ENABLE_USER_STREAM` required=no compose=yes code=True default=0
- `ENTRY_BUFFER_PCT` required=no compose=yes code=True default=0.05 alias_group=entry_buffer_pct aliases=`PUMP_ENTRY_BUFFER_PCT`
- `EXECUTION_BACKEND` required=no compose=yes code=True default=nautilus
- `FUTURES_REST_BASE` required=no compose=no code=True default=<none>
- `FUTURES_TESTNET` required=no compose=yes code=True default=1
- `FUTURES_WS_BASE` required=no compose=no code=True default=<none>
- `MAX_ENTRY_DISTANCE_PCT` required=no compose=yes code=True default=0.35 alias_group=max_entry_distance_pct aliases=`PUMP_ENTRY_MAX_DISTANCE_PCT`
- `MIN_ENTRY_NOTIONAL_USDT` required=no compose=yes code=True default=100.0 alias_group=min_entry_notional aliases=`PUMP_MIN_ENTRY_NOTIONAL_USDT`
- `PRODUCER_DEBUG_SAMPLE_RATE` required=no compose=yes code=True default=0.0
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
- `PUMP_UNIVERSE_TOP_N` required=no compose=yes code=True default=60
- `PUMP_USDT_NOTIONAL_PER_TRADE` required=no compose=yes code=True default=120.0
- `PUMP_WATCH_APPLY_VETO` required=no compose=yes code=True default=0
- `PUMP_WORKING_TYPE` required=no compose=yes code=True default=MARK_PRICE
- `PUMP_WS_MAX_STREAMS_PER_CONN` required=no compose=yes code=True default=40
- `PUMP_WS_RECONNECT_MAX` required=no compose=yes code=True default=30.0
- `PUMP_WS_RECONNECT_MIN` required=no compose=yes code=True default=1.0
- `REDIS_QUEUE_KEY` required=no compose=yes code=True default=pump_hunter:signals
- `REDIS_URL` required=no compose=yes code=True default=redis://redis:6379/0
- `REDIS_WATCH_QUEUE_KEY` required=no compose=yes code=True default=pump_hunter:watch
- `SCORE_MIN_ARM` required=no compose=yes code=True default=0.75
- `SHORT_EXTRA_SCORE` required=no compose=yes code=True default=0.1
- `SIGNAL_MODE` required=no compose=yes code=True default=arm alias_group=signal_mode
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
- `require_oi_on_arm`: `PUMP_REQUIRE_OI_ON_ARM` -> `REQUIRE_OI_ON_ARM` (precedence left-to-right)
- `signal_mode`: `SIGNAL_MODE` (precedence left-to-right)
- `watch_score_threshold`: `GK_WATCH_SCORE_THRESHOLD` -> `WATCH_SCORE_MIN` -> `AI_WATCH_SCORE_MIN` (precedence left-to-right)

## Conflicts
- None

## Where used
- `AI_ARM_SCORE_FALLBACK`: `config.py:382` `ai_arm_score_fallback=env_float("AI_ARM_SCORE_FALLBACK", 0.78),`
- `AI_DATA_PATH`: `config.py:384` `ai_data_path=os.getenv("AI_DATA_PATH", "/app/state/pump_ai.sqlite").strip(),`
- `AI_ENFORCE`: `config.py:379` `ai_enforce=env_bool("AI_ENFORCE", "1"),`
- `AI_GATEKEEPER_ENABLED`: `config.py:378` `ai_gatekeeper_enabled=env_bool("AI_GATEKEEPER_ENABLED", "1"),`
- `AI_MIN_PUMP_PROB_ARM`: `config.py:381` `ai_min_pump_prob_arm=env_float("AI_MIN_PUMP_PROB_ARM", 0.85),`
- `AI_PUMP_HORIZON_MIN`: `ai_store.py:185` `raw = os.getenv("AI_PUMP_HORIZON_MIN")`
- `AI_WATCH_SCORE_MIN`: `config.py:380` `ai_watch_score_min=env_float_any(["WATCH_SCORE_MIN", "AI_WATCH_SCORE_MIN"], 0.70),`
- `ARM_HIGH_LOOKBACK`: `config.py:365` `arm_high_lookback=env_int("ARM_HIGH_LOOKBACK", 3),`
- `ARM_SPREAD_MAX_BPS`: `config.py:303` `arm_spread_bps = env_float("ARM_SPREAD_MAX_BPS", legacy_spread_bps)`
- `ARM_TTL_SEC`: `config.py:364` `arm_ttl_sec=env_int_any(["PUMP_ARM_TTL_SEC", "ARM_TTL_SEC"], 60),`
- `BINANCE_API_KEY`: `config.py:313` `api_key=os.getenv("BINANCE_API_KEY", "").strip(),`
- `BINANCE_API_SECRET`: `config.py:314` `api_secret=os.getenv("BINANCE_API_SECRET", "").strip(),`
- `DRY_RUN`: `config.py:307` `dry_run=env_bool("DRY_RUN", "1"),`
- `ENABLE_SHORTS`: `config.py:339` `enable_shorts=env_bool("ENABLE_SHORTS", "0"),`
- `ENABLE_USER_STREAM`: `config.py:376` `enable_user_stream=env_bool("ENABLE_USER_STREAM", "0"),`
- `ENTRY_BUFFER_PCT`: `config.py:366` `entry_buffer_pct=env_float_any(["PUMP_ENTRY_BUFFER_PCT", "ENTRY_BUFFER_PCT"], 0.05),`
- `EXECUTION_BACKEND`: `config.py:291` `execution_backend = os.getenv("EXECUTION_BACKEND", "nautilus").strip().lower()`
- `FUTURES_REST_BASE`: `config.py:315` `rest_base=os.getenv("FUTURES_REST_BASE", _default_rest_base(futures_testnet)).strip().rstrip("/"),`
- `FUTURES_TESTNET`: `config.py:290` `futures_testnet = env_bool("FUTURES_TESTNET", "1")`
- `FUTURES_WS_BASE`: `config.py:316` `ws_base=os.getenv("FUTURES_WS_BASE", _default_ws_base(futures_testnet)).strip().rstrip("/"),`
- `MAX_ENTRY_DISTANCE_PCT`: `config.py:373` `max_entry_distance_pct=env_float_any(["PUMP_ENTRY_MAX_DISTANCE_PCT", "MAX_ENTRY_DISTANCE_PCT"], 0.35),`
- `MIN_ENTRY_NOTIONAL_USDT`: `config.py:329` `min_entry_notional_usdt=env_float_any(["PUMP_MIN_ENTRY_NOTIONAL_USDT", "MIN_ENTRY_NOTIONAL_USDT"], 100.0),`
- `PRODUCER_DEBUG_SAMPLE_RATE`: `config.py:383` `producer_debug_sample_rate=max(0.0, min(1.0, env_float("PRODUCER_DEBUG_SAMPLE_RATE", 0.0))),`
- `PUMP_ARM_TTL_SEC`: `config.py:364` `arm_ttl_sec=env_int_any(["PUMP_ARM_TTL_SEC", "ARM_TTL_SEC"], 60),`
- `PUMP_CLEANUP_INTERVAL_SEC`: `config.py:377` `pump_cleanup_interval_sec=env_int("PUMP_CLEANUP_INTERVAL_SEC", 60),`
- `PUMP_COOLDOWN_MINUTES`: `config.py:327` `cooldown_minutes=env_int("PUMP_COOLDOWN_MINUTES", 60),`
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
- `PUMP_INTERVAL`: `config.py:317` `interval=os.getenv("PUMP_INTERVAL", "1m").strip(),`
- `PUMP_ISOLATED_MARGIN`: `config.py:331` `isolated_margin=env_bool("PUMP_ISOLATED_MARGIN", "1"),`
- `PUMP_KLINES_LIMIT`: `config.py:318` `klines_limit=env_int("PUMP_KLINES_LIMIT", 200),`
- `PUMP_LEVERAGE`: `config.py:330` `leverage=env_int("PUMP_LEVERAGE", 5),`
- `PUMP_MAX_OPEN_POSITIONS`: `config.py:326` `max_open_positions=env_int("PUMP_MAX_OPEN_POSITIONS", 1),`
- `PUMP_MAX_SPREAD_BPS`: `config.py:301` `legacy_spread_bps = env_float("PUMP_MAX_SPREAD_BPS", 8.0)`
- `PUMP_MIN_ENTRY_NOTIONAL_USDT`: `config.py:329` `min_entry_notional_usdt=env_float_any(["PUMP_MIN_ENTRY_NOTIONAL_USDT", "MIN_ENTRY_NOTIONAL_USDT"], 100.0),`
- `PUMP_MIN_OI_CHANGE_PCT`: `config.py:348` `oi_min_change_pct=env_float_any(["PUMP_MIN_OI_CHANGE_PCT", "PUMP_OI_MIN_CHANGE_PCT"], 3.0),`
- `PUMP_MIN_OI_NOTIONAL_USDT`: `config.py:351` `env_float_any(["PUMP_MIN_OI_NOTIONAL_USDT", "PUMP_OI_MIN_NOTIONAL_USDT"], 0.0),`
- `PUMP_MIN_QUOTE_VOL_24H`: `config.py:320` `min_quote_vol_24h=env_float("PUMP_MIN_QUOTE_VOL_24H", 8_000_000.0),`
- `PUMP_OI_ALLOW_INSUFFICIENT`: `config.py:353` `oi_allow_insufficient=env_bool("PUMP_OI_ALLOW_INSUFFICIENT", "0"),`
- `PUMP_OI_ENFORCE_STAGE`: `config.py:298` `oi_enforce_stage = os.getenv("PUMP_OI_ENFORCE_STAGE", "arm").strip().lower()`
- `PUMP_OI_MIN_CHANGE_PCT`: `config.py:348` `oi_min_change_pct=env_float_any(["PUMP_MIN_OI_CHANGE_PCT", "PUMP_OI_MIN_CHANGE_PCT"], 3.0),`
- `PUMP_OI_MIN_NOTIONAL_USDT`: `config.py:351` `env_float_any(["PUMP_MIN_OI_NOTIONAL_USDT", "PUMP_OI_MIN_NOTIONAL_USDT"], 0.0),`
- `PUMP_OI_REFRESH_SEC`: `config.py:346` `oi_refresh_sec=env_int("PUMP_OI_REFRESH_SEC", 60),`
- `PUMP_OI_WINDOW_MINUTES`: `config.py:347` `oi_window_minutes=env_int("PUMP_OI_WINDOW_MINUTES", 15),`
- `PUMP_RECENT_LOOKBACK`: `config.py:368` `pump_recent_lookback=env_int("PUMP_RECENT_LOOKBACK", 5),`
- `PUMP_REQUIRE_OI_ON_ARM`: `config.py:355` `require_oi_on_arm=env_bool("PUMP_REQUIRE_OI_ON_ARM", "1"),`
- `PUMP_SCORE_MIN_ARM`: `config.py:363` `score_min_arm=env_float_any(["PUMP_SCORE_MIN_ARM", "SCORE_MIN_ARM"], 0.75),`
- `PUMP_SKIP_RECENT_PCT`: `config.py:367` `pump_skip_recent_pct=env_float_any(["PUMP_SKIP_RECENT_PUMP_PCT", "PUMP_SKIP_RECENT_PCT"], 1.5),`
- `PUMP_SKIP_RECENT_PUMP_PCT`: `config.py:367` `pump_skip_recent_pct=env_float_any(["PUMP_SKIP_RECENT_PUMP_PCT", "PUMP_SKIP_RECENT_PCT"], 1.5),`
- `PUMP_SL_PCT`: `config.py:335` `sl_pct=env_float("PUMP_SL_PCT", 1.0),`
- `PUMP_STATE_PATH`: `config.py:375` `state_path=os.getenv("PUMP_STATE_PATH", "./pump_futures_state.json").strip(),`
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
- `PUMP_UNIVERSE_TOP_N`: `config.py:319` `universe_top_n=env_int("PUMP_UNIVERSE_TOP_N", 60),`
- `PUMP_USDT_NOTIONAL_PER_TRADE`: `config.py:328` `usdt_notional_per_trade=env_float("PUMP_USDT_NOTIONAL_PER_TRADE", 120.0),`
- `PUMP_WATCH_APPLY_VETO`: `config.py:370` `watch_apply_veto=env_bool("PUMP_WATCH_APPLY_VETO", "0"),`
- `PUMP_WORKING_TYPE`: `config.py:336` `working_type=os.getenv("PUMP_WORKING_TYPE", "MARK_PRICE").strip().upper(),`
- `PUMP_WS_MAX_STREAMS_PER_CONN`: `config.py:325` `ws_max_streams_per_conn=env_int("PUMP_WS_MAX_STREAMS_PER_CONN", 40),`
- `PUMP_WS_RECONNECT_MAX`: `config.py:324` `ws_reconnect_max=env_float("PUMP_WS_RECONNECT_MAX", 30.0),`
- `PUMP_WS_RECONNECT_MIN`: `config.py:323` `ws_reconnect_min=env_float("PUMP_WS_RECONNECT_MIN", 1.0),`
- `REDIS_QUEUE_KEY`: `config.py:311` `redis_queue_key=os.getenv("REDIS_QUEUE_KEY", "pump_hunter:signals").strip(),`
- `REDIS_URL`: `config.py:310` `redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0").strip(),`
- `REDIS_WATCH_QUEUE_KEY`: `config.py:312` `redis_watch_queue_key=os.getenv("REDIS_WATCH_QUEUE_KEY", "pump_hunter:watch").strip(),`
- `SCORE_MIN_ARM`: `config.py:363` `score_min_arm=env_float_any(["PUMP_SCORE_MIN_ARM", "SCORE_MIN_ARM"], 0.75),`
- `SHORT_EXTRA_SCORE`: `config.py:374` `short_extra_score=env_float("SHORT_EXTRA_SCORE", 0.10),`
- `SIGNAL_MODE`: `config.py:295` `signal_mode = os.getenv("SIGNAL_MODE", "arm").strip().lower()`
- `WATCH_SCORE_MIN`: `config.py:380` `ai_watch_score_min=env_float_any(["WATCH_SCORE_MIN", "AI_WATCH_SCORE_MIN"], 0.70),`
- `WATCH_SPREAD_MAX_BPS`: `config.py:302` `watch_spread_bps = env_float("WATCH_SPREAD_MAX_BPS", 30.0)`

## Example env block
```env
AI_ARM_SCORE_FALLBACK=0.78  # shared
AI_DATA_PATH=/app/state/pump_ai.sqlite  # shared
AI_ENFORCE=1  # shared
AI_GATEKEEPER_ENABLED=1  # shared
AI_MIN_PUMP_PROB_ARM=0.85  # shared; alias_group:prob_threshold
AI_PUMP_HORIZON_MIN=  # shared
AI_WATCH_SCORE_MIN=0.7  # shared; alias_group:watch_score_threshold
ARM_HIGH_LOOKBACK=3  # shared
ARM_SPREAD_MAX_BPS=  # shared
ARM_TTL_SEC=60  # shared; alias_group:arm_ttl
BINANCE_API_KEY=CHANGEME  # shared
BINANCE_API_SECRET=CHANGEME  # shared
BINANCE_FUTURES_TESTNET_API_KEY=CHANGEME
BINANCE_FUTURES_TESTNET_API_SECRET=CHANGEME
DRY_RUN=1  # shared
ENABLE_SHORTS=0  # shared
ENABLE_USER_STREAM=0  # shared
ENTRY_BUFFER_PCT=0.05  # shared; alias_group:entry_buffer_pct
EXECUTION_BACKEND=nautilus  # shared
FUTURES_REST_BASE=  # shared
FUTURES_TESTNET=1  # shared
FUTURES_WS_BASE=  # shared
MAX_ENTRY_DISTANCE_PCT=0.35  # shared; alias_group:max_entry_distance_pct
MIN_ENTRY_NOTIONAL_USDT=100.0  # shared; alias_group:min_entry_notional
PRODUCER_DEBUG_SAMPLE_RATE=0.0  # shared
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
PUMP_UNIVERSE_TOP_N=60  # shared
PUMP_USDT_NOTIONAL_PER_TRADE=120.0  # shared
PUMP_WATCH_APPLY_VETO=0  # shared
PUMP_WORKING_TYPE=MARK_PRICE  # shared
PUMP_WS_MAX_STREAMS_PER_CONN=40  # shared
PUMP_WS_RECONNECT_MAX=30.0  # shared
PUMP_WS_RECONNECT_MIN=1.0  # shared
REDIS_QUEUE_KEY=pump_hunter:signals  # shared
REDIS_URL=redis://redis:6379/0  # shared
REDIS_WATCH_QUEUE_KEY=pump_hunter:watch  # shared
SCORE_MIN_ARM=0.75  # shared
SHORT_EXTRA_SCORE=0.1  # shared
SIGNAL_MODE=arm  # shared; alias_group:signal_mode
WATCH_SCORE_MIN=0.7  # shared; alias_group:watch_score_threshold
WATCH_SPREAD_MAX_BPS=30.0  # shared
```

## Shared vars
- `AI_ARM_SCORE_FALLBACK`
- `AI_DATA_PATH`
- `AI_ENFORCE`
- `AI_GATEKEEPER_ENABLED`
- `AI_MIN_PUMP_PROB_ARM`
- `AI_PUMP_HORIZON_MIN`
- `AI_WATCH_SCORE_MIN`
- `ARM_HIGH_LOOKBACK`
- `ARM_SPREAD_MAX_BPS`
- `ARM_TTL_SEC`
- `BINANCE_API_KEY`
- `BINANCE_API_SECRET`
- `DRY_RUN`
- `ENABLE_SHORTS`
- `ENABLE_USER_STREAM`
- `ENTRY_BUFFER_PCT`
- `EXECUTION_BACKEND`
- `FUTURES_REST_BASE`
- `FUTURES_TESTNET`
- `FUTURES_WS_BASE`
- `MAX_ENTRY_DISTANCE_PCT`
- `MIN_ENTRY_NOTIONAL_USDT`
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
- `REDIS_QUEUE_KEY`
- `REDIS_URL`
- `REDIS_WATCH_QUEUE_KEY`
- `SCORE_MIN_ARM`
- `SHORT_EXTRA_SCORE`
- `SIGNAL_MODE`
- `WATCH_SCORE_MIN`
- `WATCH_SPREAD_MAX_BPS`
