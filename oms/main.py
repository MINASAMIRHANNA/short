#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import importlib
import os
import time
from pathlib import Path
from typing import Any

import httpx

from binance_rest import BinanceFuturesREST
from oms.config import OmsConfig
from oms.config import load_oms_config
from oms.config import parse_redis_database_config
from oms.config import resolve_live_credentials
from oms.health import HealthServer
from oms.health import HealthState
from oms.redis_consumer import OmsRedis


def ensure_writable_dir(path: str) -> None:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)

    def _probe_write(target: Path) -> None:
        probe = target / f".oms_write_probe_{int(time.time() * 1000)}"
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        probe.unlink(missing_ok=True)

    try:
        _probe_write(p)
        return
    except Exception as first_exc:
        can_chown = (
            hasattr(os, "geteuid")
            and os.geteuid() == 0
            and os.getenv("STATE_DIR_CHOWN", "0").strip().lower() in {"1", "true", "yes", "on"}
        )
        if can_chown:
            uid = int(os.getenv("PUID", "1000"))
            gid = int(os.getenv("PGID", "1000"))
            try:
                os.chown(p, uid, gid)
            except Exception:
                pass
            try:
                _probe_write(p)
                print(
                    f"[OMS] writable dir fixed path={p} owner={uid}:{gid} via STATE_DIR_CHOWN",
                    flush=True,
                )
                return
            except Exception as second_exc:
                raise RuntimeError(
                    f"Directory not writable: {p}. Tried STATE_DIR_CHOWN=1 with PUID={uid} PGID={gid}. "
                    f"first_error={first_exc} second_error={second_exc}"
                ) from second_exc

        raise RuntimeError(
            f"Directory not writable: {p}. Set writable host perms or enable STATE_DIR_CHOWN=1 "
            f"(optionally PUID/PGID). error={first_exc}"
        ) from first_exc


def _ensure_dirs(cfg: OmsConfig) -> None:
    ensure_writable_dir("/app/state")
    ensure_writable_dir("/app/models")
    ensure_writable_dir(cfg.cache_db_path)
    ensure_writable_dir(os.path.dirname(cfg.trade_journal_path) or ".")


def _build_struct(cls: Any, kwargs: dict[str, Any]) -> Any:
    fields = getattr(cls, "__struct_fields__", None)
    if fields:
        allowed = set(fields)
        filtered = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
        return cls(**filtered)

    import inspect

    sig = inspect.signature(cls)
    allowed = set(sig.parameters.keys())
    filtered = {k: v for k, v in kwargs.items() if k in allowed and v is not None}
    return cls(**filtered)


def _resolve_binance_account_type() -> Any:
    from nautilus_trader.adapters.binance.common.enums import BinanceAccountType

    for attr in ("USDT_FUTURES", "USDT_FUTURE"):
        if hasattr(BinanceAccountType, attr):
            return getattr(BinanceAccountType, attr)

    try:
        return list(BinanceAccountType)[0]
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(f"unable to resolve BinanceAccountType: {exc}")


def _load_ids_for_allowlist(cfg: OmsConfig) -> list[str]:
    if cfg.symbol_allowlist is None:
        return []
    return [f"{sym}-PERP.BINANCE" for sym in sorted(cfg.symbol_allowlist)]


def _instrument_loading_args(cfg: OmsConfig) -> tuple[dict[str, Any], str, int]:
    load_ids = _load_ids_for_allowlist(cfg)
    if cfg.symbol_allowlist is None:
        return {
            "load_all": True,
            "instrument_provider_load_all": True,
        }, "load_all", 0
    return {
        "load_all": False,
        "load_ids": load_ids,
        "instrument_ids": load_ids,
        "instrument_provider_load_all": False,
        "instrument_provider_load_ids": load_ids,
    }, "load_ids", len(load_ids)


def _build_binance_instrument_provider_cfg(cfg: OmsConfig) -> Any | None:
    modules = []
    for module_name in (
        "nautilus_trader.adapters.binance",
        "nautilus_trader.adapters.binance.config",
        "nautilus_trader.adapters.binance.futures.config",
    ):
        try:
            modules.append(importlib.import_module(module_name))
        except Exception:
            continue

    provider_cls = None
    for module in modules:
        for name in (
            "BinanceFuturesInstrumentProviderConfig",
            "BinanceInstrumentProviderConfig",
            "InstrumentProviderConfig",
        ):
            candidate = getattr(module, name, None)
            if candidate is not None:
                provider_cls = candidate
                break
        if provider_cls is not None:
            break
    if provider_cls is None:
        return None

    loading_args, _, _ = _instrument_loading_args(cfg)
    return _build_struct(provider_cls, loading_args)


def _cached_instrument_count(node: Any) -> int | None:
    caches: list[Any] = []
    node_cache = getattr(node, "cache", None)
    if node_cache is not None:
        caches.append(node_cache)
    trader = getattr(node, "trader", None)
    trader_cache = getattr(trader, "cache", None) if trader is not None else None
    if trader_cache is not None:
        caches.append(trader_cache)

    for cache in caches:
        for name in ("instruments", "instrument_ids"):
            fn = getattr(cache, name, None)
            if not callable(fn):
                continue
            try:
                out = fn()
            except Exception:
                continue
            if isinstance(out, dict):
                return len(out)
            if isinstance(out, (list, tuple, set)):
                return len(out)
        for name in ("instrument_count", "count_instruments"):
            attr = getattr(cache, name, None)
            if attr is None:
                continue
            if callable(attr):
                try:
                    value = attr()
                except Exception:
                    continue
            else:
                value = attr
            try:
                return int(value)
            except Exception:
                continue
    return None


def build_trading_node(cfg: OmsConfig) -> Any:
    from nautilus_trader.adapters.binance import BINANCE
    from nautilus_trader.adapters.binance import BinanceDataClientConfig
    from nautilus_trader.adapters.binance import BinanceExecClientConfig
    from nautilus_trader.adapters.binance import BinanceLiveDataClientFactory
    from nautilus_trader.adapters.binance import BinanceLiveExecClientFactory
    from nautilus_trader.config import CacheConfig
    from nautilus_trader.config import DatabaseConfig
    from nautilus_trader.config import LiveDataEngineConfig
    from nautilus_trader.config import LiveExecEngineConfig
    from nautilus_trader.config import LiveRiskEngineConfig
    from nautilus_trader.config import LoggingConfig
    from nautilus_trader.config import TradingNodeConfig
    from nautilus_trader.live.node import TradingNode

    api_key, api_secret = resolve_live_credentials(cfg)
    account_type = _resolve_binance_account_type()

    common_client_kwargs = {
        "api_key": api_key,
        "api_secret": api_secret,
        "account_type": account_type,
        "testnet": cfg.futures_testnet,
        "base_url_http": cfg.rest_base,
        "base_url_ws": cfg.ws_base,
    }
    loading_args, loading_mode, load_ids_count = _instrument_loading_args(cfg)
    provider_cfg = _build_binance_instrument_provider_cfg(cfg)

    data_client_kwargs = dict(common_client_kwargs)
    data_client_kwargs.update(loading_args)
    if provider_cfg is not None:
        data_client_kwargs["instrument_provider"] = provider_cfg
        data_client_kwargs["instrument_provider_config"] = provider_cfg
        data_client_kwargs["instrument_provider_kwargs"] = loading_args
        data_client_kwargs["instrument_provider_settings"] = loading_args

    print(
        f"[OMS] instrument loading mode={loading_mode} "
        f"load_all={1 if cfg.symbol_allowlist is None else 0} "
        f"load_ids_count={load_ids_count} provider_config={'yes' if provider_cfg is not None else 'no'}",
        flush=True,
    )

    data_client_cfg = _build_struct(BinanceDataClientConfig, data_client_kwargs)
    exec_client_cfg = _build_struct(BinanceExecClientConfig, common_client_kwargs)

    db_cfg = _build_struct(DatabaseConfig, parse_redis_database_config(cfg.redis_url))
    cache_cfg = _build_struct(CacheConfig, {"database": db_cfg})

    exec_cfg = _build_struct(
        LiveExecEngineConfig,
        {
            "reconciliation": cfg.reconciliation,
            "reconciliation_lookback_mins": cfg.reconciliation_lookback_mins,
            "snapshot_orders": cfg.snapshot_orders,
            "open_check_interval_secs": cfg.open_check_interval_sec if cfg.open_check_interval_sec > 0 else None,
        },
    )

    node_cfg = _build_struct(
        TradingNodeConfig,
        {
            "trader_id": cfg.trader_id,
            "logging": _build_struct(LoggingConfig, {"log_level": "INFO"}),
            "data_engine": _build_struct(LiveDataEngineConfig, {}),
            "risk_engine": _build_struct(LiveRiskEngineConfig, {}),
            "exec_engine": exec_cfg,
            "cache": cache_cfg,
            "data_clients": {"BINANCE": data_client_cfg},
            "exec_clients": {"BINANCE": exec_client_cfg},
            "timeout_connection": 20.0,
            "timeout_reconciliation": 10.0,
        },
    )

    node = TradingNode(config=node_cfg)
    node.add_data_client_factory(BINANCE, BinanceLiveDataClientFactory)
    node.add_exec_client_factory(BINANCE, BinanceLiveExecClientFactory)
    return node


async def _run_trading_node(node: Any) -> None:
    run_async = getattr(node, "run_async", None)
    if callable(run_async):
        out = run_async()
        if asyncio.iscoroutine(out):
            await out
            return

    loop = asyncio.get_running_loop()
    await loop.run_in_executor(None, node.run)


async def _stop_trading_node(node: Any) -> None:
    stop_async = getattr(node, "stop_async", None)
    if callable(stop_async):
        out = stop_async()
        if asyncio.iscoroutine(out):
            await out
            return

    stop = getattr(node, "stop", None)
    if callable(stop):
        stop()


async def _run_legacy_executor() -> None:
    from nautilus_executor_worker import main as legacy_main

    await legacy_main()


async def _reconcile_loop(strategy: Any, cfg: OmsConfig, health: HealthState, stop_event: asyncio.Event) -> None:
    while not stop_event.is_set():
        try:
            running_attr = getattr(strategy, "is_running", False)
            running = bool(running_attr() if callable(running_attr) else running_attr)
            if running:
                await strategy.reconcile_and_repair()
            else:
                health.mark_watchdog()
        except Exception as exc:
            health.mark_error(str(exc))
            print(f"[OMS] reconcile loop error err={exc}", flush=True)

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=max(2, cfg.reconcile_interval_sec))
        except asyncio.TimeoutError:
            continue


async def _run_oms(cfg: OmsConfig) -> None:
    from oms.nautilus_runtime_patch import apply_runtime_patches
    from oms.strategy import PumpOmsStrategy

    apply_runtime_patches()
    _ensure_dirs(cfg)

    redis = OmsRedis(cfg)
    await redis.connect()

    api_key, api_secret = resolve_live_credentials(cfg)
    http_client = httpx.AsyncClient(timeout=15.0)
    rest = BinanceFuturesREST(
        client=http_client,
        key=api_key,
        secret=api_secret,
        base=cfg.rest_base,
        timeout=15.0,
    )
    await rest.ping_time_sync()

    health = HealthState(started_utc_ms=int(time.time() * 1000))
    health_server = HealthServer(health, host=cfg.health_host, port=cfg.health_port)
    await health_server.start()

    node = None
    reconcile_task: asyncio.Task | None = None
    stop_event = asyncio.Event()
    try:
        node = build_trading_node(cfg)
        node.build()
        cached_count = _cached_instrument_count(node)
        self_heal_note = "unknown" if cached_count is None else str(cached_count)
        print(f"[OMS] instrument cache count={self_heal_note}", flush=True)

        strategy = PumpOmsStrategy(cfg=cfg, redis=redis, rest=rest, health=health)
        strategy.bind_node(node)
        node.trader.add_strategy(strategy)

        print(
            f"[OMS] node start mode={cfg.oms_mode} dry_run={cfg.dry_run} testnet={cfg.futures_testnet} "
            f"reconciliation={cfg.reconciliation} lookback={cfg.reconciliation_lookback_mins} "
            f"strategy_id={cfg.strategy_id} trader_id={cfg.trader_id} "
            f"reconcile_interval_sec={cfg.reconcile_interval_sec} repair_exits={cfg.repair_exits} "
            f"max_repair_per_cycle={cfg.max_repair_per_cycle} "
            f"use_gtd={cfg.use_gtd} gtd_min_ahead_sec={cfg.gtd_min_ahead_sec}",
            flush=True,
        )
        reconcile_task = asyncio.create_task(_reconcile_loop(strategy, cfg, health, stop_event))
        await _run_trading_node(node)
    finally:
        stop_event.set()
        if reconcile_task is not None:
            reconcile_task.cancel()
            try:
                await reconcile_task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
        if node is not None:
            try:
                await _stop_trading_node(node)
            except Exception:
                pass
        await health_server.stop()
        await redis.close()
        await http_client.aclose()


async def main() -> None:
    cfg = load_oms_config()

    if cfg.oms_mode != "nautilus_oms":
        print(f"[OMS] OMS_MODE={cfg.oms_mode} -> delegating to legacy executor worker", flush=True)
        await _run_legacy_executor()
        return

    await _run_oms(cfg)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("bye", flush=True)
