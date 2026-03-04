#!/usr/bin/env python3
from __future__ import annotations

import os
from dataclasses import dataclass


def parse_bool(value: object, default: bool = False) -> bool:
    if value is None:
        return default
    text = str(value).strip()
    if "#" in text:
        text = text.split("#", 1)[0].strip()
    text = text.strip("'").strip('"').lower()
    if text in {"1", "true", "yes", "y", "on"}:
        return True
    if text in {"0", "false", "no", "n", "off", ""}:
        return False
    return default


def parse_int(value: object, default: int) -> int:
    if value is None:
        return default
    try:
        text = str(value).strip()
        if "#" in text:
            text = text.split("#", 1)[0].strip()
        if not text:
            return default
        return int(text)
    except Exception:
        return default


def parse_float(value: object, default: float) -> float:
    if value is None:
        return default
    try:
        text = str(value).strip()
        if "#" in text:
            text = text.split("#", 1)[0].strip()
        if not text:
            return default
        return float(text)
    except Exception:
        return default


def env_bool(name: str, default: str = "0") -> bool:
    return parse_bool(os.getenv(name, default), parse_bool(default, False))


def env_int(name: str, default: int) -> int:
    return parse_int(os.getenv(name), default)


def env_float(name: str, default: float) -> float:
    return parse_float(os.getenv(name), default)


def env_int_any(names: list[str], default: int) -> int:
    for name in names:
        raw = os.getenv(name)
        if raw is None:
            continue
        sentinel = 9_999_999_937
        parsed = parse_int(raw, sentinel)
        if parsed != sentinel:
            return parsed
    return default


def env_float_any(names: list[str], default: float) -> float:
    for name in names:
        raw = os.getenv(name)
        if raw is None:
            continue
        sentinel = 9_999_999_937.0
        parsed = parse_float(raw, sentinel)
        if parsed != sentinel:
            return parsed
    return default


def _default_rest_base(testnet: bool) -> str:
    return "https://demo-fapi.binance.com" if testnet else "https://fapi.binance.com"


def _default_ws_base(testnet: bool) -> str:
    return "wss://fstream.binancefuture.com" if testnet else "wss://fstream.binance.com"


@dataclass(frozen=True)
class ProducerConfig:
    futures_testnet: bool
    dry_run: bool
    execution_backend: str
    signal_mode: str
    setup_mode: str
    short_only: bool

    redis_url: str
    redis_queue_key: str
    redis_watch_queue_key: str

    api_key: str
    api_secret: str
    rest_base: str
    ws_base: str

    interval: str
    klines_limit: int

    universe_top_n: int
    min_quote_vol_24h: float
    exclude_symbols: set[str]

    http_timeout: float
    ws_reconnect_min: float
    ws_reconnect_max: float
    ws_max_streams_per_conn: int

    max_open_positions: int
    cooldown_minutes: int
    usdt_notional_per_trade: float
    min_entry_notional_usdt: float
    leverage: int
    isolated_margin: bool

    enable_tp: bool
    enable_trailing: bool
    tp_pct: float
    sl_pct: float
    working_type: str
    trail_activate_pct: float
    trail_callback_rate: float

    enable_shorts: bool

    enable_funding_filter: bool
    funding_refresh_sec: int
    funding_abs_max: float
    funding_max_long: float
    funding_min_short: float

    enable_oi_filter: bool
    oi_refresh_sec: int
    oi_window_minutes: int
    oi_min_change_pct: float
    oi_min_notional_usdt: float
    oi_allow_insufficient: bool
    oi_enforce_stage: str
    require_oi_on_arm: bool

    thr_vol_ratio_watch: float
    thr_vol_ratio_entry: float
    thr_rsi_min: float
    thr_rsi_max: float
    thr_price_pos_min: float
    thr_bb_pct_b_min: float
    thr_ret1_max_pct: float

    score_min_arm: float
    arm_ttl_sec: int
    arm_high_lookback: int
    arm_low_lookback: int
    entry_buffer_pct: float
    pump_skip_recent_pct: float
    pump_recent_lookback: int
    exh_pump_lookback: int
    exh_pump_min_pct: float
    exh_pump_max_pct: float
    exh_min_24h_change_pct: float
    exh_rsi_min: float
    exh_price_pos_min: float
    exh_bb_pct_b_min: float
    exh_ret_1m_max_pct: float
    exh_ret_5m_min_pct: float
    exh_upper_wick_ratio_min: float
    exh_close_pos_max: float
    exh_require_rsi_slope_neg: bool
    pump_max_spread_bps: float
    watch_apply_veto: bool
    watch_spread_max_bps: float
    arm_spread_max_bps: float
    max_entry_distance_pct: float
    short_extra_score: float

    state_path: str
    enable_user_stream: bool
    pump_cleanup_interval_sec: int

    ai_gatekeeper_enabled: bool
    ai_enforce: bool
    ai_watch_score_min: float
    ai_min_pump_prob_arm: float
    ai_arm_score_fallback: float
    producer_debug_sample_rate: float
    ai_data_path: str


@dataclass(frozen=True)
class ExecutorConfig:
    futures_testnet: bool
    dry_run: bool

    redis_url: str
    redis_queue_key: str
    redis_dlq_key: str
    processed_prefix: str

    idempotency_ttl_sec: int
    max_retries: int
    retry_backoff_sec: float
    brpop_timeout_sec: int

    exec_engine: str
    account_type_raw: str
    working_type: str
    isolated_margin: bool

    kill_switch: bool
    min_entry_notional_usdt: float
    trigger_gap_ticks: int
    max_open_positions: int
    cooldown_sec: int
    max_trades_per_day: int

    safety_close_on_exit_fail: bool
    arm_scan_interval_sec: int

    rest_base: str
    api_key: str
    api_secret: str
    futures_testnet_api_key: str
    futures_testnet_api_secret: str

    trade_journal_path: str


@dataclass(frozen=True)
class AIGatekeeperConfig:
    futures_testnet: bool
    dry_run: bool

    redis_url: str
    redis_watch_queue_key: str
    redis_entry_queue_key: str

    ai_gatekeeper_enabled: bool
    ai_enforce: bool
    ai_model_path: str
    ai_model_version_path: str
    ai_pump_horizon_min: int
    ai_pump_target_pct: float
    ai_max_dd_before_pump_pct: float
    ai_min_pump_prob_arm: float
    ai_watch_score_min: float
    ai_arm_score_fallback: float
    gk_watch_score_threshold: float
    gk_prob_threshold: float
    gk_bootstrap_prob_threshold: float
    gk_train_direction: str
    gk_enforce_min_pos: int
    gk_enforce_min_samples: int
    gk_fallback_allow_if_model_not_ready: bool
    gk_force_prob: float | None
    gk_debug_force_arm_above_prob: float | None
    gk_stats_key: str
    oi_enforce_stage: str
    require_oi_on_arm: bool
    allow_oi_unknown_on_arm: bool
    oi_cache_ttl_sec: int
    oi_min_usdt: float
    oi_min_to_vol_ratio: float
    ai_data_path: str
    ai_train_daily_utc_hour: int
    ai_label_scan_limit: int
    ai_train_min_samples: int
    ai_min_pos_samples: int
    ai_bootstrap_mode: bool
    ai_train_every_n_new_labels: int
    ai_label_max_per_min: int
    ai_label_lookback_days: int
    ai_bootstrap_labels_per_start: int
    label_horizon_min: int
    label_target_pct: float
    label_max_dd_pct: float
    label_pos_up_pct: float
    label_neg_up_pct: float
    ai_min_pos_samples_bootstrap: int
    ai_min_pos_samples_bootstrap_until_labels: int
    min_samples_for_train: int
    min_pos_for_train: int
    train_max_neg_to_pos_ratio: int

    rest_base: str
    binance_fapi_http_base: str
    http_timeout: float

    brpop_timeout_sec: int


def load_producer_config() -> ProducerConfig:
    futures_testnet = env_bool("FUTURES_TESTNET", "1")
    execution_backend = os.getenv("EXECUTION_BACKEND", "nautilus").strip().lower()
    if execution_backend not in {"nautilus", "legacy_rest"}:
        execution_backend = "nautilus"

    signal_mode = os.getenv("SIGNAL_MODE", "arm").strip().lower()
    if signal_mode not in {"watch", "arm", "direct", "legacy_execute"}:
        signal_mode = "arm"
    setup_mode = os.getenv("SETUP_MODE", "pre_pump").strip().lower()
    if setup_mode not in {"pre_pump", "pre_dump", "pump_exhaustion_short"}:
        setup_mode = "pre_pump"
    short_only = env_bool("SHORT_ONLY", "0")
    oi_enforce_stage = os.getenv("PUMP_OI_ENFORCE_STAGE", "arm").strip().lower()
    if oi_enforce_stage not in {"watch", "arm", "off"}:
        oi_enforce_stage = "arm"
    legacy_spread_bps = env_float("PUMP_MAX_SPREAD_BPS", 8.0)
    watch_spread_bps = env_float("WATCH_SPREAD_MAX_BPS", 30.0)
    arm_spread_bps = env_float("ARM_SPREAD_MAX_BPS", legacy_spread_bps)
    arm_high_lookback = env_int("ARM_HIGH_LOOKBACK", 3)
    arm_low_lookback = env_int("ARM_LOW_LOOKBACK", arm_high_lookback)

    return ProducerConfig(
        futures_testnet=futures_testnet,
        dry_run=env_bool("DRY_RUN", "1"),
        execution_backend=execution_backend,
        signal_mode=signal_mode,
        setup_mode=setup_mode,
        short_only=short_only,
        redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0").strip(),
        redis_queue_key=os.getenv("REDIS_QUEUE_KEY", "pump_hunter:signals").strip(),
        redis_watch_queue_key=os.getenv("REDIS_WATCH_QUEUE_KEY", "pump_hunter:watch").strip(),
        api_key=os.getenv("BINANCE_API_KEY", "").strip(),
        api_secret=os.getenv("BINANCE_API_SECRET", "").strip(),
        rest_base=os.getenv("FUTURES_REST_BASE", _default_rest_base(futures_testnet)).strip().rstrip("/"),
        ws_base=os.getenv("FUTURES_WS_BASE", _default_ws_base(futures_testnet)).strip().rstrip("/"),
        interval=os.getenv("PUMP_INTERVAL", "1m").strip(),
        klines_limit=env_int("PUMP_KLINES_LIMIT", 200),
        universe_top_n=env_int("PUMP_UNIVERSE_TOP_N", 60),
        min_quote_vol_24h=env_float("PUMP_MIN_QUOTE_VOL_24H", 8_000_000.0),
        exclude_symbols={s.strip().upper() for s in os.getenv("PUMP_EXCLUDE", "").split(",") if s.strip()},
        http_timeout=env_float("PUMP_HTTP_TIMEOUT", 15.0),
        ws_reconnect_min=env_float("PUMP_WS_RECONNECT_MIN", 1.0),
        ws_reconnect_max=env_float("PUMP_WS_RECONNECT_MAX", 30.0),
        ws_max_streams_per_conn=env_int("PUMP_WS_MAX_STREAMS_PER_CONN", 40),
        max_open_positions=env_int("PUMP_MAX_OPEN_POSITIONS", 1),
        cooldown_minutes=env_int("PUMP_COOLDOWN_MINUTES", 60),
        usdt_notional_per_trade=env_float("PUMP_USDT_NOTIONAL_PER_TRADE", 120.0),
        min_entry_notional_usdt=env_float_any(["PUMP_MIN_ENTRY_NOTIONAL_USDT", "MIN_ENTRY_NOTIONAL_USDT"], 100.0),
        leverage=env_int("PUMP_LEVERAGE", 5),
        isolated_margin=env_bool("PUMP_ISOLATED_MARGIN", "1"),
        enable_tp=env_bool("PUMP_ENABLE_TP", "1"),
        enable_trailing=env_bool("PUMP_ENABLE_TRAILING", "1"),
        tp_pct=env_float("PUMP_TP_PCT", 2.0),
        sl_pct=env_float("PUMP_SL_PCT", 1.0),
        working_type=os.getenv("PUMP_WORKING_TYPE", "MARK_PRICE").strip().upper(),
        trail_activate_pct=env_float("PUMP_TRAIL_ACTIVATE_PCT", 0.8),
        trail_callback_rate=env_float("PUMP_TRAIL_CALLBACK_RATE", 0.8),
        enable_shorts=env_bool("ENABLE_SHORTS", "0"),
        enable_funding_filter=env_bool("PUMP_ENABLE_FUNDING_FILTER", "1"),
        funding_refresh_sec=env_int("PUMP_FUNDING_REFRESH_SEC", 60),
        funding_abs_max=env_float("PUMP_FUNDING_ABS_MAX", 0.01),
        funding_max_long=env_float("PUMP_FUNDING_MAX_LONG", 0.0025),
        funding_min_short=env_float("PUMP_FUNDING_MIN_SHORT", -0.0025),
        enable_oi_filter=env_bool("PUMP_ENABLE_OI_FILTER", "1"),
        oi_refresh_sec=env_int("PUMP_OI_REFRESH_SEC", 60),
        oi_window_minutes=env_int("PUMP_OI_WINDOW_MINUTES", 15),
        oi_min_change_pct=env_float_any(["PUMP_MIN_OI_CHANGE_PCT", "PUMP_OI_MIN_CHANGE_PCT"], 3.0),
        oi_min_notional_usdt=max(
            0.0,
            env_float_any(["PUMP_MIN_OI_NOTIONAL_USDT", "PUMP_OI_MIN_NOTIONAL_USDT"], 0.0),
        ),
        oi_allow_insufficient=env_bool("PUMP_OI_ALLOW_INSUFFICIENT", "0"),
        oi_enforce_stage=oi_enforce_stage,
        require_oi_on_arm=env_bool("PUMP_REQUIRE_OI_ON_ARM", "1"),
        thr_vol_ratio_watch=env_float("PUMP_THR_VOL_RATIO_WATCH", 1.8),
        thr_vol_ratio_entry=env_float("PUMP_THR_VOL_RATIO_ENTRY", 2.5),
        thr_rsi_min=env_float("PUMP_THR_RSI_MIN", 52.0),
        thr_rsi_max=env_float("PUMP_THR_RSI_MAX", 78.0),
        thr_price_pos_min=env_float("PUMP_THR_PRICE_POS_MIN", 0.55),
        thr_bb_pct_b_min=env_float("PUMP_THR_BB_PCT_B_MIN", 0.60),
        thr_ret1_max_pct=env_float("PUMP_THR_RET1_MAX_PCT", 1.2),
        score_min_arm=env_float_any(["PUMP_SCORE_MIN_ARM", "SCORE_MIN_ARM"], 0.75),
        arm_ttl_sec=env_int_any(["PUMP_ARM_TTL_SEC", "ARM_TTL_SEC"], 60),
        arm_high_lookback=arm_high_lookback,
        arm_low_lookback=arm_low_lookback,
        entry_buffer_pct=env_float_any(["PUMP_ENTRY_BUFFER_PCT", "ENTRY_BUFFER_PCT"], 0.05),
        pump_skip_recent_pct=env_float_any(["PUMP_SKIP_RECENT_PUMP_PCT", "PUMP_SKIP_RECENT_PCT"], 1.5),
        pump_recent_lookback=env_int("PUMP_RECENT_LOOKBACK", 5),
        exh_pump_lookback=env_int("EXH_PUMP_LOOKBACK", 20),
        exh_pump_min_pct=env_float("EXH_PUMP_MIN_PCT", 2.5),
        exh_pump_max_pct=env_float("EXH_PUMP_MAX_PCT", 15.0),
        exh_min_24h_change_pct=env_float("EXH_MIN_24H_CHANGE_PCT", 6.0),
        exh_rsi_min=env_float("EXH_RSI_MIN", 70.0),
        exh_price_pos_min=env_float("EXH_PRICE_POS_MIN", 0.85),
        exh_bb_pct_b_min=env_float("EXH_BB_PCT_B_MIN", 0.88),
        exh_ret_1m_max_pct=env_float("EXH_RET_1M_MAX_PCT", -0.15),
        exh_ret_5m_min_pct=env_float("EXH_RET_5M_MIN_PCT", 1.8),
        exh_upper_wick_ratio_min=env_float("EXH_UPPER_WICK_RATIO_MIN", 0.42),
        exh_close_pos_max=env_float("EXH_CLOSE_POS_MAX", 0.65),
        exh_require_rsi_slope_neg=env_bool("EXH_REQUIRE_RSI_SLOPE_NEG", "1"),
        pump_max_spread_bps=arm_spread_bps,
        watch_apply_veto=env_bool("PUMP_WATCH_APPLY_VETO", "0"),
        watch_spread_max_bps=watch_spread_bps,
        arm_spread_max_bps=arm_spread_bps,
        max_entry_distance_pct=env_float_any(["PUMP_ENTRY_MAX_DISTANCE_PCT", "MAX_ENTRY_DISTANCE_PCT"], 0.35),
        short_extra_score=env_float("SHORT_EXTRA_SCORE", 0.10),
        state_path=os.getenv("PUMP_STATE_PATH", "./pump_futures_state.json").strip(),
        enable_user_stream=env_bool("ENABLE_USER_STREAM", "0"),
        pump_cleanup_interval_sec=env_int("PUMP_CLEANUP_INTERVAL_SEC", 60),
        ai_gatekeeper_enabled=env_bool("AI_GATEKEEPER_ENABLED", "1"),
        ai_enforce=env_bool("AI_ENFORCE", "1"),
        ai_watch_score_min=env_float_any(["WATCH_SCORE_MIN", "AI_WATCH_SCORE_MIN"], 0.70),
        ai_min_pump_prob_arm=env_float("AI_MIN_PUMP_PROB_ARM", 0.85),
        ai_arm_score_fallback=env_float("AI_ARM_SCORE_FALLBACK", 0.78),
        producer_debug_sample_rate=max(0.0, min(1.0, env_float("PRODUCER_DEBUG_SAMPLE_RATE", 0.0))),
        ai_data_path=os.getenv("AI_DATA_PATH", "/app/state/pump_ai.sqlite").strip(),
    )


def load_executor_config() -> ExecutorConfig:
    futures_testnet = env_bool("FUTURES_TESTNET", "1")
    exec_engine = os.getenv("EXEC_ENGINE", "nautilus").strip().lower()
    if exec_engine not in {"nautilus", "legacy_rest_fallback"}:
        exec_engine = "nautilus"

    return ExecutorConfig(
        futures_testnet=futures_testnet,
        dry_run=env_bool("DRY_RUN", "1"),
        redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0").strip(),
        redis_queue_key=os.getenv("REDIS_QUEUE_KEY", "pump_hunter:signals").strip(),
        redis_dlq_key=os.getenv("REDIS_DLQ_KEY", "pump_hunter:dead_letters").strip(),
        processed_prefix=os.getenv("REDIS_PROCESSED_PREFIX", "processed:").strip(),
        idempotency_ttl_sec=env_int("IDEMPOTENCY_TTL_SEC", 7 * 24 * 60 * 60),
        max_retries=env_int("EXECUTOR_MAX_RETRIES", 3),
        retry_backoff_sec=env_float("EXECUTOR_RETRY_BACKOFF_SEC", 1.5),
        brpop_timeout_sec=env_int("REDIS_BRPOP_TIMEOUT_SEC", 5),
        exec_engine=exec_engine,
        account_type_raw=os.getenv("NAUTILUS_ACCOUNT_TYPE", "usdt_future").strip(),
        working_type=os.getenv("NAUTILUS_WORKING_TYPE", os.getenv("PUMP_WORKING_TYPE", "MARK_PRICE")).strip().upper(),
        isolated_margin=env_bool("NAUTILUS_ISOLATED_MARGIN", os.getenv("PUMP_ISOLATED_MARGIN", "1")),
        kill_switch=env_bool("KILL_SWITCH", "1"),
        min_entry_notional_usdt=env_float_any(["PUMP_MIN_ENTRY_NOTIONAL_USDT", "MIN_ENTRY_NOTIONAL_USDT"], 100.0),
        trigger_gap_ticks=max(1, env_int_any(["PUMP_TRIGGER_GAP_TICKS", "TRIGGER_GAP_TICKS"], 2)),
        max_open_positions=env_int("EXECUTOR_MAX_OPEN_POSITIONS", env_int("PUMP_MAX_OPEN_POSITIONS", 1)),
        cooldown_sec=env_int("EXECUTOR_COOLDOWN_SEC", env_int("PUMP_COOLDOWN_MINUTES", 60) * 60),
        max_trades_per_day=env_int("EXECUTOR_MAX_TRADES_PER_DAY", 20),
        safety_close_on_exit_fail=env_bool("SAFETY_CLOSE_ON_EXIT_FAIL", "0"),
        arm_scan_interval_sec=env_int("ARM_SCAN_INTERVAL_SEC", 5),
        rest_base=os.getenv("FUTURES_REST_BASE", _default_rest_base(futures_testnet)).strip().rstrip("/"),
        api_key=os.getenv("BINANCE_API_KEY", "").strip(),
        api_secret=os.getenv("BINANCE_API_SECRET", "").strip(),
        futures_testnet_api_key=os.getenv("BINANCE_FUTURES_TESTNET_API_KEY", "").strip(),
        futures_testnet_api_secret=os.getenv("BINANCE_FUTURES_TESTNET_API_SECRET", "").strip(),
        trade_journal_path=os.getenv("TRADE_JOURNAL_PATH", "/app/state/trades.jsonl").strip(),
    )


def load_ai_gatekeeper_config() -> AIGatekeeperConfig:
    futures_testnet = env_bool("FUTURES_TESTNET", "1")
    horizon_min = env_int("AI_PUMP_HORIZON_MIN", 10)
    target_pct = env_float("AI_PUMP_TARGET_PCT", 3.0)
    max_dd_pct = env_float("AI_MAX_DD_BEFORE_PUMP_PCT", 1.0)
    label_horizon_min = max(1, env_int("LABEL_HORIZON_MIN", horizon_min))
    label_target_pct = env_float("LABEL_TARGET_PCT", target_pct)
    label_max_dd_pct = env_float("LABEL_MAX_DD_PCT", 0.8)
    label_pos_up_pct = env_float("LABEL_POS_UP_PCT", 1.2)
    label_neg_up_pct = env_float("LABEL_NEG_UP_PCT", 0.4)
    gk_watch_score_threshold = env_float_any(
        ["GK_WATCH_SCORE_THRESHOLD", "WATCH_SCORE_MIN", "AI_WATCH_SCORE_MIN"],
        0.70,
    )
    gk_prob_raw = os.getenv("GK_PROB_THRESHOLD")
    if gk_prob_raw is None or not str(gk_prob_raw).strip():
        gk_prob_threshold = env_float("AI_MIN_PUMP_PROB_ARM", 0.85)
    else:
        gk_prob_threshold = parse_float(gk_prob_raw, env_float("AI_MIN_PUMP_PROB_ARM", 0.85))
    gk_bootstrap_prob_threshold = max(
        0.0,
        min(1.0, env_float("GK_BOOTSTRAP_PROB_THRESHOLD", 0.90)),
    )
    gk_train_direction = os.getenv("GK_TRAIN_DIRECTION", "both").strip().lower()
    if gk_train_direction not in {"both", "long", "short"}:
        gk_train_direction = "both"
    gk_force_prob_raw = os.getenv("GK_FORCE_PROB")
    gk_force_prob = None
    if gk_force_prob_raw is not None and str(gk_force_prob_raw).strip():
        try:
            gk_force_prob = max(0.0, min(1.0, float(str(gk_force_prob_raw).strip())))
        except Exception:
            gk_force_prob = None
    gk_debug_force_arm_above_prob_raw = os.getenv("GK_DEBUG_FORCE_ARM_ABOVE_PROB")
    gk_debug_force_arm_above_prob = None
    if gk_debug_force_arm_above_prob_raw is not None and str(gk_debug_force_arm_above_prob_raw).strip():
        try:
            gk_debug_force_arm_above_prob = max(
                0.0,
                min(1.0, float(str(gk_debug_force_arm_above_prob_raw).strip())),
            )
        except Exception:
            gk_debug_force_arm_above_prob = None
    oi_enforce_stage = os.getenv("OI_ENFORCE_STAGE", os.getenv("PUMP_OI_ENFORCE_STAGE", "arm")).strip().lower()
    if oi_enforce_stage not in {"arm", "signal", "off"}:
        oi_enforce_stage = "arm"
    require_oi_on_arm = parse_bool(
        os.getenv("REQUIRE_OI_ON_ARM", os.getenv("PUMP_REQUIRE_OI_ON_ARM", "0")),
        False,
    )
    allow_oi_unknown_on_arm = parse_bool(os.getenv("ALLOW_OI_UNKNOWN_ON_ARM", "1"), True)
    oi_cache_ttl_sec = max(5, env_int("OI_CACHE_TTL_SEC", 45))
    oi_min_usdt = max(0.0, env_float_any(["MIN_OI_USDT", "PUMP_MIN_OI_NOTIONAL_USDT"], 0.0))
    oi_min_to_vol_ratio = max(0.0, env_float("MIN_OI_TO_VOL_RATIO", 0.0))
    min_samples_for_train = max(
        20,
        env_int("MIN_SAMPLES_FOR_TRAIN", env_int("AI_MIN_TRAIN_SAMPLES", env_int("AI_TRAIN_MIN_SAMPLES", 500))),
    )
    min_pos_for_train = max(
        1,
        env_int("MIN_POS_FOR_TRAIN", env_int("AI_MIN_POS_SAMPLES", 30)),
    )
    return AIGatekeeperConfig(
        futures_testnet=futures_testnet,
        dry_run=env_bool("DRY_RUN", "1"),
        redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0").strip(),
        redis_watch_queue_key=os.getenv("REDIS_WATCH_QUEUE_KEY", "pump_hunter:watch").strip(),
        redis_entry_queue_key=os.getenv("REDIS_QUEUE_KEY", "pump_hunter:signals").strip(),
        ai_gatekeeper_enabled=env_bool("AI_GATEKEEPER_ENABLED", "1"),
        ai_enforce=env_bool("AI_ENFORCE", "1"),
        ai_model_path=os.getenv("AI_MODEL_PATH", "/app/models/current/model.pkl").strip(),
        ai_model_version_path=os.getenv("AI_MODEL_VERSION_PATH", "/app/models/current/version.json").strip(),
        ai_pump_horizon_min=horizon_min,
        ai_pump_target_pct=target_pct,
        ai_max_dd_before_pump_pct=max_dd_pct,
        ai_min_pump_prob_arm=env_float("AI_MIN_PUMP_PROB_ARM", 0.85),
        ai_watch_score_min=env_float("AI_WATCH_SCORE_MIN", 0.70),
        ai_arm_score_fallback=env_float("AI_ARM_SCORE_FALLBACK", 0.78),
        gk_watch_score_threshold=gk_watch_score_threshold,
        gk_prob_threshold=gk_prob_threshold,
        gk_bootstrap_prob_threshold=gk_bootstrap_prob_threshold,
        gk_train_direction=gk_train_direction,
        gk_enforce_min_pos=max(1, env_int("GK_ENFORCE_MIN_POS", 30)),
        gk_enforce_min_samples=max(1, env_int("GK_ENFORCE_MIN_SAMPLES", min_samples_for_train)),
        gk_fallback_allow_if_model_not_ready=env_bool("GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY", "1"),
        gk_force_prob=gk_force_prob,
        gk_debug_force_arm_above_prob=gk_debug_force_arm_above_prob,
        gk_stats_key=os.getenv("GK_STATS_KEY", "pump_hunter:gk_stats").strip(),
        oi_enforce_stage=oi_enforce_stage,
        require_oi_on_arm=require_oi_on_arm,
        allow_oi_unknown_on_arm=allow_oi_unknown_on_arm,
        oi_cache_ttl_sec=oi_cache_ttl_sec,
        oi_min_usdt=oi_min_usdt,
        oi_min_to_vol_ratio=oi_min_to_vol_ratio,
        ai_data_path=os.getenv("AI_DATA_PATH", "/app/state/pump_ai.sqlite").strip(),
        ai_train_daily_utc_hour=max(0, min(23, env_int("AI_TRAIN_DAILY_UTC_HOUR", 0))),
        ai_label_scan_limit=max(50, env_int("AI_LABEL_SCAN_LIMIT", 500)),
        ai_train_min_samples=min_samples_for_train,
        ai_min_pos_samples=min_pos_for_train,
        ai_bootstrap_mode=env_bool("AI_BOOTSTRAP_MODE", "1"),
        ai_train_every_n_new_labels=max(1, env_int("AI_TRAIN_EVERY_N_NEW_LABELS", 200)),
        ai_label_max_per_min=max(1, env_int("AI_LABEL_MAX_PER_MIN", 30)),
        ai_label_lookback_days=max(1, env_int("AI_LABEL_LOOKBACK_DAYS", 3)),
        ai_bootstrap_labels_per_start=max(1, env_int("AI_BOOTSTRAP_LABELS_PER_START", 200)),
        label_horizon_min=label_horizon_min,
        label_target_pct=label_target_pct,
        label_max_dd_pct=label_max_dd_pct,
        label_pos_up_pct=label_pos_up_pct,
        label_neg_up_pct=label_neg_up_pct,
        ai_min_pos_samples_bootstrap=max(
            1,
            env_int_any(["AI_MIN_POS_SAMPLES_BOOTSTRAP", "MIN_POS_SAMPLES_BOOTSTRAP"], 5),
        ),
        ai_min_pos_samples_bootstrap_until_labels=max(
            0,
            env_int("MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS", 1000),
        ),
        min_samples_for_train=min_samples_for_train,
        min_pos_for_train=min_pos_for_train,
        train_max_neg_to_pos_ratio=max(1, env_int("TRAIN_MAX_NEG_TO_POS_RATIO", 20)),
        rest_base=os.getenv("FUTURES_REST_BASE", _default_rest_base(futures_testnet)).strip().rstrip("/"),
        binance_fapi_http_base=os.getenv(
            "BINANCE_FAPI_HTTP_BASE",
            os.getenv("FUTURES_REST_BASE", _default_rest_base(futures_testnet)),
        ).strip().rstrip("/"),
        http_timeout=env_float("PUMP_HTTP_TIMEOUT", 15.0),
        brpop_timeout_sec=max(1, env_int("REDIS_BRPOP_TIMEOUT_SEC", 5)),
    )
