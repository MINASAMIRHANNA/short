#!/usr/bin/env python3
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from urllib.parse import urlparse


def env_bool(name: str, default: str = "0") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw.strip())
    except Exception:
        return default


def env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return float(raw.strip())
    except Exception:
        return default


def env_int_any(names: list[str], default: int) -> int:
    for name in names:
        raw = os.getenv(name)
        if raw is None:
            continue
        try:
            return int(raw.strip())
        except Exception:
            continue
    return default


def env_float_any(names: list[str], default: float) -> float:
    for name in names:
        raw = os.getenv(name)
        if raw is None:
            continue
        try:
            return float(raw.strip())
        except Exception:
            continue
    return default


@dataclass(frozen=True)
class OmsConfig:
    oms_mode: str
    trader_id: str
    strategy_id: str

    futures_testnet: bool
    dry_run: bool
    kill_switch: bool

    redis_url: str
    redis_queue_key: str
    redis_dlq_key: str
    processed_prefix: str

    idempotency_ttl_sec: int
    max_retries: int
    retry_backoff_sec: float
    brpop_timeout_sec: int

    cache_db_path: str
    reconciliation: bool
    reconciliation_lookback_mins: int | None

    rest_base: str
    ws_base: str
    api_key: str
    api_secret: str
    futures_testnet_api_key: str
    futures_testnet_api_secret: str

    reconcile_interval_sec: int
    repair_exits: bool
    max_repair_per_cycle: int
    exit_repair_min_interval_sec: int
    exit_state_ttl_sec: int
    # Backward-compatible aliases used in existing code paths.
    arm_check_interval_sec: int
    exit_repair_enabled: bool
    trigger_gap_ticks: int
    min_entry_notional_usdt: float
    max_open_positions: int
    cooldown_sec: int
    max_trades_per_day: int

    symbol_allowlist: set[str] | None
    use_bracket_entry: bool
    use_gtd: bool
    gtd_min_ahead_sec: int
    oms_ttl_sec: int
    snapshot_orders: bool
    open_check_interval_sec: int

    trade_journal_path: str
    health_host: str
    health_port: int


def _default_rest_base(testnet: bool) -> str:
    return "https://demo-fapi.binance.com" if testnet else "https://fapi.binance.com"


def _default_ws_base(testnet: bool) -> str:
    return "wss://fstream.binancefuture.com" if testnet else "wss://fstream.binance.com"


def _parse_allowlist(raw: str) -> set[str] | None:
    """
    Empty allowlist means allow all symbols.
    Special value '*' also means allow all symbols.
    """
    normalized = (raw or "").strip()
    if not normalized or normalized == "*":
        return None

    out: set[str] = set()
    for tok in normalized.split(","):
        sym = tok.strip().upper()
        if not sym:
            continue
        if sym == "*":
            return None
        out.add(sym)
    return out or None


def sanitize_strategy_id(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return "PHF-001-OMS"

    normalized = re.sub(r"\s+", "", raw)
    if "-" in normalized:
        return normalized

    compact = normalized.replace("_", "")
    match = re.fullmatch(r"([A-Za-z]+)(\d+)", compact)
    if match:
        return f"{match.group(1)}-{match.group(2)}-OMS"

    return f"{normalized}-OMS"


def parse_redis_database_config(redis_url: str) -> dict[str, object]:
    """
    Convert REDIS_URL to kwargs compatible with Nautilus DatabaseConfig.
    The Nautilus cache DB supports Redis in current stable docs.
    """
    parsed = urlparse(redis_url)
    host = parsed.hostname or "redis"
    port = parsed.port or 6379
    username = parsed.username
    password = parsed.password
    ssl = parsed.scheme.lower() in {"rediss"}
    return {
        "type": "redis",
        "host": host,
        "port": port,
        "username": username,
        "password": password,
        "ssl": ssl,
        "timeout": 20,
    }


def resolve_live_credentials(cfg: OmsConfig) -> tuple[str, str]:
    if cfg.futures_testnet:
        api_key = cfg.futures_testnet_api_key or cfg.api_key
        api_secret = cfg.futures_testnet_api_secret or cfg.api_secret
    else:
        api_key = cfg.api_key
        api_secret = cfg.api_secret
    return api_key.strip(), api_secret.strip()


def load_oms_config() -> OmsConfig:
    futures_testnet = env_bool("FUTURES_TESTNET", "1")

    oms_mode = os.getenv("OMS_MODE", os.getenv("EXECUTOR_MODE", "nautilus_oms")).strip().lower()
    if not oms_mode:
        oms_mode = "nautilus_oms"

    lookback_raw = env_int("NAUTILUS_RECONCILIATION_LOOKBACK_MINS", 0)
    reconciliation_lookback_mins = lookback_raw if lookback_raw > 0 else None

    allowlist_raw = os.getenv("OMS_SYMBOL_ALLOWLIST", os.getenv("PUMP_SYMBOL_ALLOWLIST", "")).strip()
    trader_id = os.getenv("TRADER_ID", "PHF-001").strip() or "PHF-001"
    strategy_raw = (
        os.getenv("OMS_STRATEGY_ID")
        or os.getenv("STRATEGY_ID")
        or os.getenv("NAUTILUS_STRATEGY_ID")
        or f"{trader_id}-OMS"
    )
    strategy_id = sanitize_strategy_id(strategy_raw)
    if strategy_id != (strategy_raw or "").strip():
        print(
            f"[OMS][config] warning strategy_id sanitized original={strategy_raw!r} sanitized={strategy_id!r}",
            flush=True,
        )

    return OmsConfig(
        oms_mode=oms_mode,
        trader_id=trader_id,
        strategy_id=strategy_id,
        futures_testnet=futures_testnet,
        dry_run=env_bool("DRY_RUN", "1"),
        kill_switch=env_bool("KILL_SWITCH", "1"),
        redis_url=os.getenv("REDIS_URL", "redis://redis:6379/0").strip(),
        redis_queue_key=os.getenv("REDIS_QUEUE_KEY", "pump_hunter:signals").strip(),
        redis_dlq_key=os.getenv("REDIS_DLQ_KEY", "pump_hunter:dead_letters").strip(),
        processed_prefix=os.getenv("REDIS_PROCESSED_PREFIX", "processed:").strip(),
        idempotency_ttl_sec=env_int("IDEMPOTENCY_TTL_SEC", 7 * 24 * 60 * 60),
        max_retries=env_int("EXECUTOR_MAX_RETRIES", 3),
        retry_backoff_sec=env_float("EXECUTOR_RETRY_BACKOFF_SEC", 1.5),
        brpop_timeout_sec=max(1, env_int("REDIS_BRPOP_TIMEOUT_SEC", 5)),
        cache_db_path=os.getenv("NAUTILUS_CACHE_DB", "/app/cache").strip(),
        reconciliation=env_bool("NAUTILUS_RECONCILIATION", "1"),
        reconciliation_lookback_mins=reconciliation_lookback_mins,
        rest_base=os.getenv("FUTURES_REST_BASE", _default_rest_base(futures_testnet)).strip().rstrip("/"),
        ws_base=os.getenv("FUTURES_WS_BASE", _default_ws_base(futures_testnet)).strip().rstrip("/"),
        api_key=os.getenv("BINANCE_API_KEY", "").strip(),
        api_secret=os.getenv("BINANCE_API_SECRET", "").strip(),
        futures_testnet_api_key=os.getenv("BINANCE_FUTURES_TESTNET_API_KEY", "").strip(),
        futures_testnet_api_secret=os.getenv("BINANCE_FUTURES_TESTNET_API_SECRET", "").strip(),
        reconcile_interval_sec=max(
            2,
            env_int_any(["OMS_RECONCILE_INTERVAL_SEC", "ARM_CHECK_INTERVAL_SEC"], 15),
        ),
        repair_exits=env_bool("OMS_REPAIR_EXITS", os.getenv("EXIT_REPAIR_ENABLED", "1")),
        max_repair_per_cycle=max(1, env_int("OMS_MAX_REPAIR_PER_CYCLE", 20)),
        exit_repair_min_interval_sec=max(1, env_int("OMS_EXIT_REPAIR_MIN_INTERVAL_SEC", 30)),
        exit_state_ttl_sec=max(60, env_int("OMS_EXIT_STATE_TTL_SEC", 7 * 24 * 60 * 60)),
        arm_check_interval_sec=max(
            2,
            env_int_any(["OMS_RECONCILE_INTERVAL_SEC", "ARM_CHECK_INTERVAL_SEC"], 15),
        ),
        exit_repair_enabled=env_bool("OMS_REPAIR_EXITS", os.getenv("EXIT_REPAIR_ENABLED", "1")),
        trigger_gap_ticks=max(1, env_int_any(["TRIGGER_GAP_TICKS", "PUMP_TRIGGER_GAP_TICKS"], 2)),
        min_entry_notional_usdt=env_float_any(["PUMP_MIN_ENTRY_NOTIONAL_USDT", "MIN_ENTRY_NOTIONAL_USDT"], 100.0),
        max_open_positions=env_int("EXECUTOR_MAX_OPEN_POSITIONS", env_int("PUMP_MAX_OPEN_POSITIONS", 1)),
        cooldown_sec=max(0, env_int("EXECUTOR_COOLDOWN_SEC", env_int("PUMP_COOLDOWN_MINUTES", 60) * 60)),
        max_trades_per_day=max(1, env_int("EXECUTOR_MAX_TRADES_PER_DAY", 20)),
        symbol_allowlist=_parse_allowlist(allowlist_raw),
        use_bracket_entry=env_bool("OMS_USE_BRACKET_ENTRY", "1"),
        use_gtd=env_bool("OMS_USE_GTD", "1"),
        gtd_min_ahead_sec=max(605, env_int("OMS_GTD_MIN_AHEAD_SEC", 610)),
        oms_ttl_sec=max(1, env_int_any(["OMS_TTL_SEC", "PUMP_ARM_TTL_SEC", "ARM_TTL_SEC"], 60)),
        snapshot_orders=env_bool("OMS_SNAPSHOT_ORDERS", "0"),
        open_check_interval_sec=max(0, env_int("OMS_OPEN_CHECK_INTERVAL_SEC", 0)),
        trade_journal_path=os.getenv("TRADE_JOURNAL_PATH", "/app/state/trades.jsonl").strip(),
        health_host=os.getenv("OMS_HEALTH_HOST", "0.0.0.0").strip() or "0.0.0.0",
        health_port=max(1, env_int("OMS_HEALTH_PORT", 8080)),
    )
