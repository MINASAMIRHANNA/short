#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import inspect
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime
from datetime import timezone
from decimal import Decimal
from decimal import InvalidOperation
from decimal import ROUND_DOWN
from typing import Any

from binance_rest import BinanceFuturesREST
from binance_rest import floor_to_step
from binance_rest import parse_symbol_filters
from config import env_bool
from oms.config import OmsConfig
from oms.config import sanitize_strategy_id
from oms.gtd_utils import GTDExpiryPlan
from oms.gtd_utils import compute_gtd_expiry_plan
from oms.health import HealthState
from oms.redis_consumer import OmsRedis
from oms.schemas import parse_signal
from oms.schemas import signal_prefix
from signal_event import SignalEventV1

# Nautilus imports are runtime requirements for OMS mode.
from nautilus_trader.config import StrategyConfig
from nautilus_trader.model.enums import OrderSide
from nautilus_trader.model.enums import OrderType
from nautilus_trader.model.enums import TimeInForce
from nautilus_trader.model.enums import TriggerType
from nautilus_trader.model.identifiers import ClientOrderId
from nautilus_trader.model.identifiers import InstrumentId
from nautilus_trader.trading.strategy import Strategy

try:
    from nautilus_trader.model.enums import ContingencyType
except Exception:  # pragma: no cover - compatibility fallback
    ContingencyType = None

try:
    from nautilus_trader.model.enums import TrailingOffsetType
except Exception:  # pragma: no cover - compatibility fallback
    TrailingOffsetType = None

try:
    from nautilus_trader.model import Price
    from nautilus_trader.model import Quantity
except Exception:  # pragma: no cover - compatibility fallback
    from nautilus_trader.model.objects import Price
    from nautilus_trader.model.objects import Quantity


def utc_ms() -> int:
    return int(time.time() * 1000)


def yyyymmdd_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d")


def ensure_parent(path: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)


def _to_decimal(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value).strip())
    except Exception:
        return Decimal("0")


def _to_decimal_str(value: Decimal) -> str:
    s = format(value, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


def _floor_to_increment(value: Decimal, increment: Decimal) -> Decimal:
    if increment <= 0:
        return value
    units = (value / increment).to_integral_value(rounding=ROUND_DOWN)
    return units * increment


def _debug_rounding_enabled() -> bool:
    return env_bool("DEBUG_ROUNDING", "0")


def _as_name_str(value: Any) -> str:
    if isinstance(value, str):
        return value
    raw_value = getattr(value, "value", None)
    if isinstance(raw_value, str):
        return raw_value
    to_str = getattr(value, "to_str", None)
    if callable(to_str):
        try:
            s = to_str()
            if isinstance(s, str):
                return s
        except Exception:
            pass
    return str(value)


def _strategy_id_to_str(value: Any) -> str | None:
    if value is None:
        return None
    raw_value = getattr(value, "value", None)
    if raw_value is not None:
        return str(raw_value)
    return str(value)


def _force_cfg_name_str(cfg_obj: Any) -> Any:
    name_val = getattr(cfg_obj, "name", None)
    if name_val is None:
        return cfg_obj
    fixed = _as_name_str(name_val)

    if isinstance(name_val, str):
        return cfg_obj

    # 1) direct attribute set
    try:
        setattr(cfg_obj, "name", fixed)
        return cfg_obj
    except Exception:
        pass

    # 2) msgspec/custom replace
    replace = getattr(cfg_obj, "replace", None)
    if callable(replace):
        try:
            return replace(name=fixed)
        except Exception:
            pass

    # 3) dataclasses.replace
    try:
        import dataclasses

        if dataclasses.is_dataclass(cfg_obj):
            return dataclasses.replace(cfg_obj, name=fixed)
    except Exception:
        pass

    # 4) dict-ish reconstruction
    to_dict = getattr(cfg_obj, "to_dict", None)
    if callable(to_dict):
        try:
            payload = to_dict()
            if isinstance(payload, dict):
                payload["name"] = fixed
                return cfg_obj.__class__(**payload)
        except Exception:
            pass

    return cfg_obj


@dataclass
class SignalPlan:
    signal: SignalEventV1
    symbol: str
    instrument_id: str
    direction: str
    side_entry: str
    side_exit: str
    qty_raw: str
    qty_rounded: str
    qty_step: str
    min_qty: str
    tick_size: str
    trigger_raw: str
    trigger_rounded: str
    trigger_reference: str
    trigger_gap_ticks: int
    notional_usdt: float
    expires_at_utc_ms: int
    working_type: str
    entry_client_id: str
    sl_client_id: str
    tp_client_id: str
    tr_client_id: str


class PumpOmsStrategy(Strategy):
    """Redis-driven OMS strategy for Pump Hunter ARM_ENTRY signals."""

    def __init__(
        self,
        *,
        cfg: OmsConfig,
        redis: OmsRedis,
        rest: BinanceFuturesREST,
        health: HealthState,
    ) -> None:
        strategy_id = _strategy_id_to_str(sanitize_strategy_id(cfg.strategy_id))
        strategy_name = _as_name_str(strategy_id)
        strategy_kwargs: dict[str, Any] = {
            "manage_contingent_orders": True,
            "manage_gtd_expiry": True,
        }

        # Ensure string-only fields are always plain str.
        config_params = set(inspect.signature(StrategyConfig).parameters.keys())
        if "strategy_id" in config_params:
            # Keep logger/component ID path safe in Nautilus 1.222.0: str|None only.
            strategy_kwargs["strategy_id"] = None
        if "name" in config_params:
            strategy_kwargs["name"] = _as_name_str(strategy_name)
        if "order_id_tag" in config_params:
            strategy_kwargs["order_id_tag"] = _as_name_str(strategy_name)
        if "external_order_claim_tag" in config_params:
            strategy_kwargs["external_order_claim_tag"] = _as_name_str(strategy_name)

        filtered_kwargs = {k: v for k, v in strategy_kwargs.items() if k in config_params}
        try:
            strategy_cfg = StrategyConfig(**filtered_kwargs)
        except TypeError as exc:
            # Compatibility fallback for versions expecting string strategy_id.
            msg = str(exc)
            if "Expected a str" in msg and "StrategyId" in msg and "strategy_id" in filtered_kwargs:
                filtered_kwargs["strategy_id"] = strategy_id
                strategy_cfg = StrategyConfig(**filtered_kwargs)
                print(
                    f"[OMS] warning strategy_id_type_fallback strategy_id={strategy_id} reason={msg}",
                    flush=True,
                )
            else:
                raise

        strategy_cfg = _force_cfg_name_str(strategy_cfg)
        cfg_name = getattr(strategy_cfg, "name", None)
        assert cfg_name is None or isinstance(cfg_name, str), (
            f"strategy_cfg.name must be str|None, got {type(cfg_name)}"
        )
        assert strategy_cfg.strategy_id is None or isinstance(strategy_cfg.strategy_id, str), (
            f"strategy_id must be str|None, got {type(strategy_cfg.strategy_id)}"
        )

        super().__init__(config=strategy_cfg)
        self.cfg = cfg
        self.redis = redis
        self.rest = rest
        self.health = health

        self._running = False
        self._tasks: set[asyncio.Task] = set()
        self._exchange_info_refresh_ms = 0
        self._symbol_filters: dict[str, dict[str, Any]] = {}
        self._node: Any = None
        self._local_order_map: dict[str, str] = {}
        self._entry_submitted: set[str] = set()
        self._exit_submitted: set[str] = set()
        self._orphan_cancelled_ids: set[str] = set()
        self._cancel_unknown_seen: set[str] = set()
        self._probe_unavailable_logged = False
        self._reconcile_lock = asyncio.Lock()

    def bind_node(self, node: Any) -> None:
        self._node = node

    def _log(self, msg: str) -> None:
        print(f"[OMS] {msg}", flush=True)

    def _audit(self, row: dict[str, Any]) -> None:
        ensure_parent(self.cfg.trade_journal_path)
        out = dict(row)
        out.setdefault("ts_utc_ms", utc_ms())
        with open(self.cfg.trade_journal_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(out, separators=(",", ":"), ensure_ascii=True) + "\n")

    def on_start(self) -> None:
        self._running = True
        self._log(
            "start "
            f"strategy_id={self.cfg.strategy_id} "
            f"dry_run={self.cfg.dry_run} kill_switch={self.cfg.kill_switch} "
            f"queue={self.cfg.redis_queue_key} recon={self.cfg.reconciliation} "
            f"lookback={self.cfg.reconciliation_lookback_mins} "
            f"reconcile_interval_sec={self.cfg.reconcile_interval_sec} "
            f"repair_exits={self.cfg.repair_exits} "
            f"max_repair_per_cycle={self.cfg.max_repair_per_cycle} "
            f"exit_repair_min_interval_sec={self.cfg.exit_repair_min_interval_sec} "
            f"snapshot_orders={self.cfg.snapshot_orders} "
            f"open_check_interval_sec={self.cfg.open_check_interval_sec} "
            f"use_gtd={self.cfg.use_gtd} "
            f"gtd_min_ahead_sec={self.cfg.gtd_min_ahead_sec} "
            f"oms_ttl_sec={self.cfg.oms_ttl_sec} "
            f"trigger_gap_ticks={self.cfg.trigger_gap_ticks} "
            f"min_entry_notional={self.cfg.min_entry_notional_usdt:.3f}"
        )
        if self.cfg.symbol_allowlist is None:
            self._log("symbol_allowlist=ALL")
        else:
            self._log(f"symbol_allowlist={sorted(self.cfg.symbol_allowlist)}")

        self._create_task(self._consume_loop(), name="consume")
        self._create_task(self._preload_active_instruments(), name="preload_instruments")

    def on_stop(self) -> None:
        self._running = False
        for task in list(self._tasks):
            task.cancel()
        self._tasks.clear()

    def on_order_filled(self, event: Any) -> None:
        self._create_task(self._on_order_filled_async(event), name="on_order_filled")

    def on_order_rejected(self, event: Any) -> None:
        self._create_task(self._on_order_rejected_async(event), name="on_order_rejected")

    def on_order_denied(self, event: Any) -> None:
        self._create_task(self._on_order_rejected_async(event), name="on_order_denied")

    def on_order_accepted(self, event: Any) -> None:
        self._create_task(self._on_order_accepted_async(event), name="on_order_accepted")

    def _create_task(self, coro: Any, *, name: str) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)

        def _done(t: asyncio.Task) -> None:
            self._tasks.discard(t)
            if t.cancelled():
                return
            exc = t.exception()
            if exc is not None:
                self.health.mark_error(f"task={name} err={exc}")
                self._log(f"task error name={name} err={exc}")

        task.add_done_callback(_done)

    async def _consume_loop(self) -> None:
        while self._running:
            result = await self.redis.consume()
            if result.payload is None:
                continue

            payload = result.payload
            parsed = None
            signal_id = "unknown"
            try:
                parsed = parse_signal(payload)
                event = parsed.event
                signal_id = event.signal_id
                if event.event_type != "ARM_ENTRY":
                    self._log(f"skip event_type={event.event_type} signal_id={event.signal_id}")
                    continue

                processed = await self.redis.mark_processed_once(event.signal_id)
                if not processed:
                    self._log(f"already processed signal_id={event.signal_id}")
                    continue

                await self._handle_signal(event)
            except Exception as exc:
                if parsed is not None:
                    try:
                        await self.redis.clear_processed(signal_id)
                    except Exception:
                        pass
                if parsed is not None:
                    requeued, attempts = await self.redis.requeue_or_dlq(
                        signal_id=signal_id,
                        payload=payload,
                        reason=str(exc),
                    )
                    action = "requeued" if requeued else "dead_lettered"
                    self._log(
                        f"process error signal_id={signal_id} action={action} attempts={attempts} err={exc}"
                    )
                else:
                    self._log(f"drop invalid payload err={exc}")
                self.health.mark_error(str(exc))
                await asyncio.sleep(self.cfg.retry_backoff_sec)

    async def reconcile_and_repair(self) -> dict[str, int]:
        async with self._reconcile_lock:
            self.health.mark_watchdog()
            force_requested = await self._handle_force_reconcile_flag()
            stale_arms_canceled = await self._cancel_expired_arms()

            summary = {
                "open_positions_count": 0,
                "open_orders_count": 0,
                "exits_missing_detected": 0,
                "exits_repaired": 0,
                "stale_arms_canceled": stale_arms_canceled,
            }
            if self.cfg.repair_exits:
                repair_summary = await self._repair_exits_for_open_positions(
                    max_repairs=self.cfg.max_repair_per_cycle,
                )
                summary.update(repair_summary)
                summary["stale_arms_canceled"] = stale_arms_canceled

            self.health.update_reconcile_stats(
                open_positions_count=summary["open_positions_count"],
                open_orders_count=summary["open_orders_count"],
                exits_missing_detected=summary["exits_missing_detected"],
                exits_repaired=summary["exits_repaired"],
                stale_arms_canceled=summary["stale_arms_canceled"],
            )
            await self.redis.set_json("oms:last_reconcile", {"ts_utc_ms": utc_ms(), "source": "loop"}, ex=3600)

            self._log(
                "reconcile ok "
                f"open_positions={summary['open_positions_count']} "
                f"open_orders={summary['open_orders_count']} "
                f"exits_missing={summary['exits_missing_detected']} "
                f"exits_repaired={summary['exits_repaired']} "
                f"stale_arms_canceled={summary['stale_arms_canceled']} "
                f"forced={int(force_requested)}"
            )

            return summary

    async def _handle_force_reconcile_flag(self) -> bool:
        flag = await self.redis.get_json("oms:force_reconcile")
        if not flag:
            return False
        await self.redis.set_json("oms:last_reconcile", {"ts_utc_ms": utc_ms(), "source": "manual"}, ex=3600)
        await self.redis.queue.delete("oms:force_reconcile")

        trader = getattr(self._node, "trader", None)
        if trader is not None:
            fn = getattr(trader, "check_residuals", None)
            if callable(fn):
                try:
                    fn()
                except Exception as exc:
                    self._log(f"manual reconcile call failed err={exc}")
            fn_async = getattr(trader, "check_residuals_async", None)
            if callable(fn_async):
                try:
                    out = fn_async()
                    if inspect.isawaitable(out):
                        await out
                except Exception as exc:
                    self._log(f"manual reconcile async failed err={exc}")

        self._log("reconcile requested via redis flag")
        return True

    async def _handle_signal(self, event: SignalEventV1) -> None:
        self.health.mark_signal()

        latency = max(0, utc_ms() - event.ts_utc_ms)
        self._log(
            f"consume signal_id={event.signal_id} symbol={event.symbol} direction={event.direction} latency_ms={latency}"
        )

        ok, reason = await self._risk_gate(event)
        if not ok:
            self._log(f"skip signal_id={event.signal_id} reason={reason}")
            self._audit(
                {
                    "action": "arm_skipped",
                    "signal_id": event.signal_id,
                    "symbol": event.symbol,
                    "direction": event.direction,
                    "score": event.score,
                    "reason": reason,
                    "latency_ms": latency,
                }
            )
            return

        try:
            plan = await self._build_plan(event)
        except Exception as exc:
            err = str(exc)
            if "symbol_not_found_exchange_info:" in err:
                reason = "symbol_not_on_futures_exchange"
                self._log(f"skip signal_id={event.signal_id} symbol={event.symbol} reason={reason}")
                await self._persist_state(
                    event.signal_id,
                    {
                        "status": "SKIPPED",
                        "symbol": event.symbol.upper(),
                        "direction": event.direction,
                        "reason": reason,
                        "error": err,
                        "event": event.model_dump(mode="json"),
                        "updated_utc_ms": utc_ms(),
                    },
                )
                self._audit(
                    {
                        "action": "arm_skipped",
                        "signal_id": event.signal_id,
                        "symbol": event.symbol.upper(),
                        "direction": event.direction,
                        "score": event.score,
                        "reason": reason,
                        "details": {"error": err},
                    }
                )
                return
            raise
        instrument_ok = await self._ensure_instrument_available(plan.instrument_id)
        if not instrument_ok:
            reason = "instrument_not_found"
            self._log(
                f"skip signal_id={event.signal_id} symbol={plan.symbol} reason={reason} instrument_id={plan.instrument_id}"
            )
            await self._persist_state(
                event.signal_id,
                {
                    "status": "SKIPPED",
                    "symbol": plan.symbol,
                    "direction": event.direction,
                    "entry_client_id": plan.entry_client_id,
                    "reason": reason,
                    "event": event.model_dump(mode="json"),
                    "plan": self._plan_to_dict(plan),
                    "updated_utc_ms": utc_ms(),
                },
            )
            self._audit(
                {
                    "action": "arm_skipped",
                    "signal_id": event.signal_id,
                    "symbol": plan.symbol,
                    "direction": event.direction,
                    "score": event.score,
                    "reason": reason,
                    "plan": self._plan_to_dict(plan),
                }
            )
            return

        existing_state = await self.redis.get_json(self._state_key(event.signal_id))
        if existing_state and str(existing_state.get("status", "")).upper() in {
            "ARMED",
            "ENTRY_SUBMITTED",
            "ENTRY_FILLED",
            "EXITS_ATTACHED",
            "POSITION_OPEN",
        }:
            self._log(
                f"skip signal_id={event.signal_id} reason=existing_state status={existing_state.get('status')}"
            )
            return

        duplicate_external = await self._entry_exists_externally(plan.symbol, plan.entry_client_id)
        if duplicate_external:
            self._log(
                f"skip signal_id={event.signal_id} reason=existing_external_entry client_order_id={plan.entry_client_id}"
            )
            await self._persist_state(
                event.signal_id,
                {
                    "status": "ENTRY_EXISTS",
                    "symbol": plan.symbol,
                    "direction": event.direction,
                    "entry_client_id": plan.entry_client_id,
                    "updated_utc_ms": utc_ms(),
                },
            )
            await self._persist_client_map(plan.entry_client_id, event.signal_id)
            return

        await self._persist_client_map(plan.entry_client_id, event.signal_id)
        self._local_order_map[plan.entry_client_id] = event.signal_id

        if self.cfg.dry_run:
            self._log(
                "would place entry "
                f"client_order_id={plan.entry_client_id} symbol={plan.symbol} side={plan.side_entry} "
                f"qty={plan.qty_rounded} trigger_raw={plan.trigger_raw} trigger_q={plan.trigger_rounded}"
            )
            await self._persist_state(
                event.signal_id,
                {
                    "status": "DRY_RUN",
                    "symbol": plan.symbol,
                    "direction": event.direction,
                    "entry_client_id": plan.entry_client_id,
                    "sl_client_id": plan.sl_client_id,
                    "tp_client_id": plan.tp_client_id,
                    "tr_client_id": plan.tr_client_id,
                    "event": event.model_dump(mode="json"),
                    "plan": self._plan_to_dict(plan),
                    "updated_utc_ms": utc_ms(),
                },
            )
            self._audit(
                {
                    "action": "arm_dry_run",
                    "signal_id": event.signal_id,
                    "symbol": plan.symbol,
                    "direction": event.direction,
                    "score": event.score,
                    "latency_ms": latency,
                    "plan": self._plan_to_dict(plan),
                }
            )
            return

        await self._persist_state(
            event.signal_id,
            {
                "status": "ENTRY_SUBMITTING",
                "symbol": plan.symbol,
                "direction": event.direction,
                "entry_client_id": plan.entry_client_id,
                "sl_client_id": plan.sl_client_id,
                "tp_client_id": plan.tp_client_id,
                "tr_client_id": plan.tr_client_id,
                "event": event.model_dump(mode="json"),
                "plan": self._plan_to_dict(plan),
                "updated_utc_ms": utc_ms(),
            },
        )

        submit = await self._submit_entry(event, plan)
        if not submit.get("ok"):
            err = submit.get("error", "submit_failed")
            self._log(f"submit failed signal_id={event.signal_id} err={err}")
            await self.redis.remove_armed(event.signal_id)
            await self._persist_state(
                event.signal_id,
                {
                    "status": "ARM_FAILED",
                    "symbol": plan.symbol,
                    "direction": event.direction,
                    "entry_client_id": plan.entry_client_id,
                    "error": submit.get("error"),
                    "event": event.model_dump(mode="json"),
                    "plan": self._plan_to_dict(plan),
                    "updated_utc_ms": utc_ms(),
                },
            )
            self._audit(
                {
                    "action": "arm_failed",
                    "signal_id": event.signal_id,
                    "symbol": plan.symbol,
                    "direction": event.direction,
                    "score": event.score,
                    "reason": submit.get("error"),
                    "plan": self._plan_to_dict(plan),
                }
            )
            return

        latest_state = await self.redis.get_json(self._state_key(event.signal_id))
        latest_status = str((latest_state or {}).get("status", "")).upper()
        if latest_status in {"ARM_FAILED", "ENTRY_DENIED"}:
            self._log(
                f"entry terminal before arm signal_id={event.signal_id} status={latest_status} "
                f"client_order_id={plan.entry_client_id}"
            )
            await self.redis.remove_armed(event.signal_id)
            return

        await self.redis.save_armed(
            event.signal_id,
            {
                "signal_id": event.signal_id,
                "symbol": plan.symbol,
                "direction": event.direction,
                "entry_client_id": plan.entry_client_id,
                "sl_client_id": plan.sl_client_id,
                "tp_client_id": plan.tp_client_id,
                "tr_client_id": plan.tr_client_id,
                "expires_at_utc_ms": plan.expires_at_utc_ms,
                "working_type": plan.working_type,
                "event": event.model_dump(mode="json"),
                "plan": self._plan_to_dict(plan),
                "entry_submit_mode": submit.get("mode", "ENTRY_ONLY"),
                "entry_status": "SUBMITTED_LOCAL",
                "entry_accepted": False,
                "entry_denied": False,
                "created_utc_ms": utc_ms(),
            },
            plan.expires_at_utc_ms,
        )
        await self.redis.set_symbol_cooldown(plan.symbol, utc_ms() + self.cfg.cooldown_sec * 1000)
        await self.redis.increment_daily_trade_count(yyyymmdd_utc())

        await self._persist_state(
            event.signal_id,
            {
                "status": "ENTRY_SUBMITTED",
                "symbol": plan.symbol,
                "direction": event.direction,
                "entry_client_id": plan.entry_client_id,
                "sl_client_id": plan.sl_client_id,
                "tp_client_id": plan.tp_client_id,
                "tr_client_id": plan.tr_client_id,
                "event": event.model_dump(mode="json"),
                "plan": self._plan_to_dict(plan),
                "entry_submit_mode": submit.get("mode", "ENTRY_ONLY"),
                "entry_status": "SUBMITTED_LOCAL",
                "updated_utc_ms": utc_ms(),
            },
        )
        self._entry_submitted.add(event.signal_id)

        self._log(
            f"submit entry client_order_id={plan.entry_client_id} symbol={plan.symbol} "
            f"mode={submit.get('mode')} status=ENTRY_SUBMITTED"
        )
        self._audit(
            {
                "action": "arm_created",
                "signal_id": event.signal_id,
                "symbol": plan.symbol,
                "direction": event.direction,
                "score": event.score,
                "trigger_price": plan.trigger_rounded,
                "entry_client_order_id": plan.entry_client_id,
                "plan": self._plan_to_dict(plan),
                "submit": submit,
            }
        )

    async def _risk_gate(self, event: SignalEventV1) -> tuple[bool, str]:
        if self.cfg.kill_switch and not self.cfg.dry_run:
            return False, "kill_switch_enabled"

        symbol = event.symbol.upper()
        if self.cfg.symbol_allowlist is not None and symbol not in self.cfg.symbol_allowlist:
            return False, "symbol_not_in_allowlist"

        if event.notional_usdt < self.cfg.min_entry_notional_usdt:
            return False, "min_notional"

        cooldown_until = await self.redis.get_symbol_cooldown(symbol)
        if cooldown_until > utc_ms():
            return False, f"symbol_cooldown_until={cooldown_until}"

        open_positions = await self._count_open_positions()
        if open_positions >= self.cfg.max_open_positions:
            return False, f"open_positions={open_positions}"

        trades_today = await self.redis.get_daily_trade_count(yyyymmdd_utc())
        if trades_today >= self.cfg.max_trades_per_day:
            return False, f"max_trades_per_day_reached={trades_today}"

        return True, "ok"

    async def _count_open_positions(self) -> int:
        if self.cfg.dry_run:
            return 0
        if not self.rest.key or not self.rest.secret:
            return 0

        pr = await self.rest.position_risk()
        if isinstance(pr, dict) and pr.get("ok") is False:
            return 0

        count = 0
        seen: set[str] = set()
        for row in pr:
            try:
                symbol = str(row.get("symbol", "")).upper()
                amt = float(row.get("positionAmt", "0") or 0)
                if abs(amt) > 1e-12 and symbol not in seen:
                    seen.add(symbol)
                    count += 1
            except Exception:
                continue
        return count

    async def _symbol_position_amt(self, symbol: str) -> float:
        if self.cfg.dry_run:
            return 0.0
        if not self.rest.key or not self.rest.secret:
            return 0.0

        pr = await self.rest.position_risk()
        if isinstance(pr, dict) and pr.get("ok") is False:
            return 0.0

        total = 0.0
        for row in pr:
            try:
                if str(row.get("symbol", "")).upper() != symbol.upper():
                    continue
                total += float(row.get("positionAmt", "0") or 0)
            except Exception:
                continue
        return total

    def _cache_handle(self) -> Any:
        cache = getattr(self, "cache", None)
        if cache is not None:
            return cache
        if self._node is not None:
            node_cache = getattr(self._node, "cache", None)
            if node_cache is not None:
                return node_cache
            trader = getattr(self._node, "trader", None)
            trader_cache = getattr(trader, "cache", None) if trader is not None else None
            if trader_cache is not None:
                return trader_cache
        return None

    def _instrument_in_cache(self, instrument_id: str) -> bool:
        cache = self._cache_handle()
        if cache is None:
            return False

        try:
            iid_obj = InstrumentId.from_str(instrument_id)
        except Exception:
            iid_obj = instrument_id

        for method_name in ("instrument", "get_instrument", "instrument_for_id"):
            method = getattr(cache, method_name, None)
            if not callable(method):
                continue
            for arg in (iid_obj, instrument_id):
                try:
                    out = method(arg)
                except Exception:
                    continue
                if out is not None:
                    return True

        for method_name in ("contains_instrument", "has_instrument"):
            method = getattr(cache, method_name, None)
            if not callable(method):
                continue
            for arg in (iid_obj, instrument_id):
                try:
                    if bool(method(arg)):
                        return True
                except Exception:
                    continue

        instrument_method = getattr(cache, "instruments", None)
        if callable(instrument_method):
            try:
                instruments = instrument_method()
                if isinstance(instruments, dict):
                    if instrument_id in instruments:
                        return True
                    for key in instruments.keys():
                        if str(key) == instrument_id:
                            return True
            except Exception:
                pass
        return False

    def _can_probe_instrument_cache(self) -> bool:
        cache = self._cache_handle()
        if cache is None:
            return False
        for method_name in (
            "instrument",
            "get_instrument",
            "instrument_for_id",
            "contains_instrument",
            "has_instrument",
            "instruments",
        ):
            if callable(getattr(cache, method_name, None)):
                return True
        return False

    async def _refresh_instruments_once(self, instrument_id: str) -> None:
        targets = [
            self._node,
            getattr(self._node, "data_engine", None) if self._node is not None else None,
            getattr(self._node, "trader", None) if self._node is not None else None,
        ]
        method_names = (
            "load_instruments",
            "load_instruments_async",
            "reload_instruments",
            "reload_instruments_async",
            "refresh_instruments",
            "refresh_instruments_async",
        )

        try:
            iid_obj = InstrumentId.from_str(instrument_id)
        except Exception:
            iid_obj = instrument_id

        for target in targets:
            if target is None:
                continue
            for method_name in method_names:
                method = getattr(target, method_name, None)
                if not callable(method):
                    continue
                for args in (([iid_obj],), ([instrument_id],), tuple()):
                    try:
                        out = method(*args)
                        if inspect.isawaitable(out):
                            await out
                        self._log(
                            f"instrument refresh called method={method_name} instrument_id={instrument_id}"
                        )
                        return
                    except TypeError:
                        continue
                    except Exception as exc:
                        self._log(
                            f"instrument refresh failed method={method_name} instrument_id={instrument_id} err={exc}"
                        )
                        break

    async def _ensure_instrument_available(self, instrument_id: str) -> bool:
        if not self._can_probe_instrument_cache():
            if not self._probe_unavailable_logged:
                self._probe_unavailable_logged = True
                self._log("instrument cache probe unavailable; skipping strict cache existence check")
            return True
        if self._instrument_in_cache(instrument_id):
            return True
        await self._refresh_instruments_once(instrument_id)
        return self._instrument_in_cache(instrument_id)

    async def _refresh_exchange_info(self, force: bool = False) -> None:
        now = utc_ms()
        if not force and now - self._exchange_info_refresh_ms < 5 * 60 * 1000 and self._symbol_filters:
            return

        info = await self.rest.exchange_info()
        symbols = info.get("symbols", []) if isinstance(info, dict) else []
        fresh: dict[str, dict[str, Any]] = {}
        for row in symbols:
            if not isinstance(row, dict):
                continue
            sym = str(row.get("symbol", "")).upper()
            if not sym:
                continue
            fresh[sym] = row

        if fresh:
            self._symbol_filters = fresh
            self._exchange_info_refresh_ms = now

    async def _preload_active_instruments(self) -> None:
        if not self._can_probe_instrument_cache():
            return
        symbols: set[str] = set()
        if self.cfg.symbol_allowlist:
            symbols.update({str(sym).upper() for sym in self.cfg.symbol_allowlist if str(sym).strip()})
        if not self.cfg.dry_run and self.rest.key and self.rest.secret:
            try:
                pr = await self.rest.position_risk()
                if isinstance(pr, list):
                    for row in pr:
                        if not isinstance(row, dict):
                            continue
                        symbol = str(row.get("symbol", "")).upper().strip()
                        if not symbol:
                            continue
                        try:
                            amt = float(row.get("positionAmt", "0") or 0)
                        except Exception:
                            amt = 0.0
                        if abs(amt) > 1e-12:
                            symbols.add(symbol)
            except Exception as exc:
                self._log(f"preload instruments skip position risk err={exc}")
        if not symbols:
            return
        loaded = 0
        for symbol in sorted(symbols):
            instrument_id = f"{symbol}-PERP.BINANCE"
            try:
                ok = await self._ensure_instrument_available(instrument_id)
                if ok:
                    loaded += 1
            except Exception as exc:
                self._log(f"preload instrument failed instrument_id={instrument_id} err={exc}")
            await asyncio.sleep(0.02)
        self._log(f"preload instruments complete requested={len(symbols)} loaded={loaded}")

    async def _get_symbol_info(self, symbol: str) -> dict[str, Any]:
        await self._refresh_exchange_info()
        info = self._symbol_filters.get(symbol.upper())
        if info:
            return info
        await self._refresh_exchange_info(force=True)
        info = self._symbol_filters.get(symbol.upper())
        if not info:
            raise RuntimeError(f"symbol_not_found_exchange_info:{symbol}")
        return info

    async def _build_plan(self, event: SignalEventV1) -> SignalPlan:
        symbol = event.symbol.upper()
        info = await self._get_symbol_info(symbol)
        filters = parse_symbol_filters(info)

        mark_data = await self.rest.premium_index(symbol)
        mark_price = 0.0
        if isinstance(mark_data, dict):
            try:
                mark_price = float(mark_data.get("markPrice", 0.0) or 0.0)
            except Exception:
                mark_price = 0.0

        last_price = await self.rest.ticker_price(symbol)
        ref_price = mark_price if event.exits.working_type == "MARK_PRICE" and mark_price > 0 else last_price
        if ref_price <= 0:
            ref_price = last_price
        if ref_price <= 0:
            raise RuntimeError(f"invalid_reference_price:{symbol}")

        qty_step = _to_decimal(filters.qty_step)
        min_qty = _to_decimal(filters.qty_min)
        tick = _to_decimal(filters.price_tick)

        qty_raw = _to_decimal(event.notional_usdt) / _to_decimal(ref_price)
        qty_q = _to_decimal(floor_to_step(qty_raw, qty_step))

        # Ensure configured minimum notional is respected after quantization.
        min_notional = _to_decimal(self.cfg.min_entry_notional_usdt)
        if qty_q * _to_decimal(ref_price) < min_notional:
            target_qty = min_notional / _to_decimal(ref_price)
            qty_q = _to_decimal(floor_to_step(target_qty, qty_step))
            while qty_q * _to_decimal(ref_price) < min_notional:
                qty_q += qty_step

        if qty_q < min_qty:
            qty_q = min_qty

        if qty_q <= 0:
            raise RuntimeError("qty_zero_after_quantization")

        trigger_raw = _to_decimal(event.entry.trigger_price)
        trigger_q = _to_decimal(floor_to_step(trigger_raw, tick))

        gap = tick * Decimal(max(1, self.cfg.trigger_gap_ticks))
        ref = _to_decimal(ref_price)

        if event.direction == "LONG":
            min_allowed = ref + gap
            if min_allowed <= 0:
                raise RuntimeError("trigger_validation_failed")
            if trigger_q < min_allowed:
                trigger_q = _floor_to_increment(min_allowed, tick)
                while trigger_q < min_allowed:
                    trigger_q += tick
        else:
            max_allowed = ref - gap
            if max_allowed <= 0:
                raise RuntimeError("trigger_validation_failed")
            if trigger_q > max_allowed:
                trigger_q = _floor_to_increment(max_allowed, tick)
            if trigger_q >= ref:
                trigger_q -= tick
            if trigger_q <= 0:
                raise RuntimeError("trigger_would_immediately_trigger")

        if event.direction == "LONG" and not (trigger_q > ref):
            raise RuntimeError("trigger_would_immediately_trigger")
        if event.direction == "SHORT" and not (trigger_q < ref):
            raise RuntimeError("trigger_would_immediately_trigger")

        entry_cid = f"phf-entry-{signal_prefix(event.signal_id)}"
        sl_cid = f"phf-exit-sl-{signal_prefix(event.signal_id)}"
        tp_cid = f"phf-exit-tp-{signal_prefix(event.signal_id)}"
        tr_cid = f"phf-exit-tr-{signal_prefix(event.signal_id)}"

        if _debug_rounding_enabled():
            self._log(
                f"rounding signal_id={event.signal_id} symbol={symbol} "
                f"qty_raw={qty_raw} qty_q={qty_q} trigger_raw={trigger_raw} trigger_q={trigger_q} "
                f"tick={tick} step={qty_step}"
            )

        return SignalPlan(
            signal=event,
            symbol=symbol,
            instrument_id=f"{symbol}-PERP.BINANCE",
            direction=event.direction,
            side_entry="BUY" if event.direction == "LONG" else "SELL",
            side_exit="SELL" if event.direction == "LONG" else "BUY",
            qty_raw=_to_decimal_str(qty_raw),
            qty_rounded=_to_decimal_str(qty_q),
            qty_step=_to_decimal_str(qty_step),
            min_qty=_to_decimal_str(min_qty),
            tick_size=_to_decimal_str(tick),
            trigger_raw=_to_decimal_str(trigger_raw),
            trigger_rounded=_to_decimal_str(trigger_q),
            trigger_reference=_to_decimal_str(ref),
            trigger_gap_ticks=max(1, self.cfg.trigger_gap_ticks),
            notional_usdt=float(event.notional_usdt),
            expires_at_utc_ms=int(event.entry.expires_at_utc_ms),
            working_type=event.exits.working_type,
            entry_client_id=entry_cid,
            sl_client_id=sl_cid,
            tp_client_id=tp_cid,
            tr_client_id=tr_cid,
        )

    async def _entry_exists_externally(self, symbol: str, entry_client_id: str) -> bool:
        if self.cfg.dry_run:
            return False
        if not self.rest.key or not self.rest.secret:
            return False

        result = await self.rest.query_order(symbol=symbol, orig_client_order_id=entry_client_id)
        if isinstance(result, dict) and result.get("ok") is False:
            err = result.get("error")
            if isinstance(err, dict):
                code = int(err.get("code", 0) or 0)
                if code in {-2013, -2011}:
                    return False
            return False

        if isinstance(result, dict):
            status = str(result.get("status", "")).upper()
            return status not in {"", "CANCELED", "EXPIRED", "REJECTED"}

        return False

    def _is_unknown_order_error(self, resp: Any) -> bool:
        if not isinstance(resp, dict):
            return False
        if resp.get("ok") is not False:
            return False
        err = resp.get("error")
        if isinstance(err, dict):
            try:
                code = int(err.get("code", 0) or 0)
            except Exception:
                code = 0
            msg = str(err.get("msg", ""))
            if code in {-2011, -2013}:
                return True
            if "unknown order" in msg.lower():
                return True
        text = str(err or resp)
        return "unknown order" in text.lower()

    def _extract_binance_error_code(self, resp: Any) -> int | None:
        if not isinstance(resp, dict):
            return None
        err = resp.get("error")
        if not isinstance(err, dict):
            return None
        try:
            return int(err.get("code", 0) or 0)
        except Exception:
            return None

    def _entry_desired_expire_dt(self, plan: SignalPlan, now_utc: datetime) -> datetime:
        now_ms = int(now_utc.timestamp() * 1000)
        desired_ms = int(plan.expires_at_utc_ms or 0)
        if desired_ms <= now_ms:
            desired_ms = now_ms + int(self.cfg.oms_ttl_sec * 1000)
        return datetime.fromtimestamp(desired_ms / 1000.0, tz=timezone.utc)

    def _entry_gtd_plan(self, plan: SignalPlan) -> GTDExpiryPlan:
        now_utc = datetime.now(timezone.utc)
        desired = self._entry_desired_expire_dt(plan, now_utc)
        return compute_gtd_expiry_plan(
            now_utc=now_utc,
            ttl_sec=int(self.cfg.oms_ttl_sec),
            gtd_min_ahead_sec=int(self.cfg.gtd_min_ahead_sec),
            desired_expiry_utc=desired,
        )

    async def _submit_entry(self, event: SignalEventV1, plan: SignalPlan) -> dict[str, Any]:
        try:
            if not await self._ensure_instrument_available(plan.instrument_id):
                return {"ok": False, "error": f"instrument_not_found:{plan.instrument_id}"}
            gtd_plan: GTDExpiryPlan | None = None
            if self.cfg.use_gtd:
                gtd_plan = self._entry_gtd_plan(plan)
                managed_ttl_sec = max(0, int((int(plan.expires_at_utc_ms) - utc_ms()) / 1000))
                desired_delta = (gtd_plan.desired_expiry_utc - gtd_plan.now_utc).total_seconds()
                if desired_delta < 600.0:
                    self._log(
                        "warn gtd expiry below_binance_min "
                        f"signal_id={event.signal_id} client_order_id={plan.entry_client_id} "
                        f"desired_delta_sec={desired_delta:.3f} "
                        f"forcing_min_ahead_sec={max(int(self.cfg.gtd_min_ahead_sec), 605)}"
                    )
                self._log(
                    "entry expiry "
                    f"signal_id={event.signal_id} "
                    f"managed_ttl_sec={managed_ttl_sec} configured_ttl_sec={self.cfg.oms_ttl_sec} "
                    f"desired_expire_utc={gtd_plan.desired_expiry_utc.isoformat()} "
                    f"min_required_expire_utc={gtd_plan.min_required_expiry_utc.isoformat()} "
                    f"effective_expire_utc={gtd_plan.effective_expiry_utc.isoformat()} "
                    f"delta_sec={gtd_plan.delta_sec:.3f}"
                )
            if self.cfg.use_bracket_entry and event.exits.enable_tp and not event.exits.enable_trailing:
                bracket_ok = await self._submit_bracket_entry(event, plan, gtd_plan=gtd_plan)
                if bracket_ok:
                    return {"ok": True, "mode": "BRACKET"}
                self._log(
                    f"bracket submit fallback signal_id={event.signal_id} client_order_id={plan.entry_client_id}"
                )

            order = self._build_entry_stop_order(plan, gtd_plan=gtd_plan)
            self.submit_order(order)
            return {"ok": True, "mode": "ENTRY_ONLY"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    async def _submit_bracket_entry(
        self,
        event: SignalEventV1,
        plan: SignalPlan,
        *,
        gtd_plan: GTDExpiryPlan | None = None,
    ) -> bool:
        try:
            side = OrderSide.BUY if plan.side_entry == "BUY" else OrderSide.SELL
            instrument_id = InstrumentId.from_str(plan.instrument_id)
            qty = self._mk_qty(plan.qty_rounded)
            trigger = self._mk_price(plan.trigger_rounded)

            sl_price, tp_price = self._entry_based_exit_prices(
                direction=event.direction,
                entry_price=float(plan.trigger_rounded),
                sl_pct=event.exits.sl_pct,
                tp_pct=event.exits.tp_pct,
                tick_size=plan.tick_size,
            )
            sl_trigger = self._mk_price(sl_price)
            tp_limit = self._mk_price(tp_price)

            kwargs = {
                "instrument_id": instrument_id,
                "order_side": side,
                "quantity": qty,
                "entry_price": trigger,
                "entry_trigger_price": trigger,
                "sl_trigger_price": sl_trigger,
                "tp_price": tp_limit,
                "entry_order_type": getattr(OrderType, "MARKET_IF_TOUCHED", OrderType.LIMIT),
                "sl_order_type": getattr(OrderType, "STOP_MARKET", OrderType.STOP_LIMIT),
                "tp_order_type": getattr(OrderType, "LIMIT", OrderType.LIMIT),
                "trigger_type": self._trigger_type(plan.working_type),
                "entry_client_order_id": self._mk_client_id(plan.entry_client_id),
                "sl_client_order_id": self._mk_client_id(plan.sl_client_id),
                "tp_client_order_id": self._mk_client_id(plan.tp_client_id),
                "reduce_only": False,
            }
            if self.cfg.use_gtd:
                gtd = gtd_plan or self._entry_gtd_plan(plan)
                kwargs["time_in_force"] = TimeInForce.GTD
                kwargs["expire_time"] = gtd.effective_expiry_utc
                self._log(
                    "entry gtd submit "
                    f"client_order_id={plan.entry_client_id} "
                    f"now_utc={gtd.now_utc.isoformat()} expiry_utc={gtd.effective_expiry_utc.isoformat()} "
                    f"delta_sec={gtd.delta_sec:.3f} trigger_price={plan.trigger_rounded} "
                    f"trigger_type={plan.working_type}"
                )
            else:
                kwargs["time_in_force"] = TimeInForce.GTC
            if ContingencyType is not None:
                kwargs["contingency_type"] = getattr(ContingencyType, "OCO", getattr(ContingencyType, "OUO", None))

            order_list = self._order_factory_call("bracket", **kwargs)
            self.submit_order_list(order_list)
            return True
        except Exception as exc:
            self._log(f"bracket submit failed signal_id={event.signal_id} err={exc}")
            return False

    def _build_entry_stop_order(self, plan: SignalPlan, *, gtd_plan: GTDExpiryPlan | None = None) -> Any:
        side = OrderSide.BUY if plan.side_entry == "BUY" else OrderSide.SELL
        instrument_id = InstrumentId.from_str(plan.instrument_id)
        kwargs = {
            "instrument_id": instrument_id,
            "order_side": side,
            "quantity": self._mk_qty(plan.qty_rounded),
            "trigger_price": self._mk_price(plan.trigger_rounded),
            "trigger_type": self._trigger_type(plan.working_type),
            "client_order_id": self._mk_client_id(plan.entry_client_id),
            "reduce_only": False,
        }
        if self.cfg.use_gtd:
            gtd = gtd_plan or self._entry_gtd_plan(plan)
            kwargs["time_in_force"] = TimeInForce.GTD
            kwargs["expire_time"] = gtd.effective_expiry_utc
            self._log(
                "entry gtd submit "
                f"client_order_id={plan.entry_client_id} "
                f"now_utc={gtd.now_utc.isoformat()} expiry_utc={gtd.effective_expiry_utc.isoformat()} "
                f"delta_sec={gtd.delta_sec:.3f} trigger_price={plan.trigger_rounded} "
                f"trigger_type={plan.working_type}"
            )
        else:
            kwargs["time_in_force"] = TimeInForce.GTC
        return self._order_factory_call("stop_market", **kwargs)

    async def _on_order_filled_async(self, event: Any) -> None:
        client_id = self._event_client_id(event)
        if not client_id:
            return

        signal_id = await self._signal_id_from_client_id(client_id)
        if not signal_id:
            return

        state = await self.redis.get_json(self._state_key(signal_id))
        if not state:
            return

        symbol = str(state.get("symbol", ""))
        if not symbol:
            return

        entry_id = str(state.get("entry_client_id", ""))
        if client_id == entry_id:
            self._log(f"entry filled signal_id={signal_id} symbol={symbol} client_order_id={client_id}")
            await self.redis.remove_armed(signal_id)
            state["status"] = "ENTRY_FILLED"
            state["entry_fill_utc_ms"] = utc_ms()
            fill_price = self._event_fill_price(event)
            if fill_price > 0:
                state["entry_fill_price"] = fill_price
            await self._persist_state(signal_id, state)
            self._audit(
                {
                    "action": "entry_filled",
                    "signal_id": signal_id,
                    "symbol": symbol,
                    "details": {"client_order_id": client_id},
                }
            )
            await self._attach_exits_for_signal(signal_id, state)
            return

        if client_id in {
            str(state.get("sl_client_id", "")),
            str(state.get("tp_client_id", "")),
            str(state.get("tr_client_id", "")),
        }:
            self._log(f"exit filled signal_id={signal_id} symbol={symbol} client_order_id={client_id}")
            exit_state = await self._load_exit_state(signal_id, state)
            role = self._exit_role_from_state(state, client_id)
            if role is not None:
                exit_state[f"{role}_status"] = "filled"
                exit_state["last_attempt_ts"] = utc_ms()
                await self._persist_exit_state(signal_id, exit_state)
            state["status"] = "EXIT_FILLED"
            state["exit_fill_utc_ms"] = utc_ms()
            state["last_exit_client_id"] = client_id
            await self._persist_state(signal_id, state)
            self._audit(
                {
                    "action": "exit_filled",
                    "signal_id": signal_id,
                    "symbol": symbol,
                    "details": {"client_order_id": client_id},
                }
            )

    async def _on_order_accepted_async(self, event: Any) -> None:
        client_id = self._event_client_id(event)
        if not client_id:
            return

        signal_id = await self._signal_id_from_client_id(client_id)
        if not signal_id:
            return

        state = await self.redis.get_json(self._state_key(signal_id))
        if not state:
            return

        entry_id = str(state.get("entry_client_id", ""))
        if client_id != entry_id:
            role = self._exit_role_from_state(state, client_id)
            if role is not None:
                exit_state = await self._load_exit_state(signal_id, state)
                exit_state[f"{role}_status"] = "open"
                exit_state["last_attempt_ts"] = utc_ms()
                await self._persist_exit_state(signal_id, exit_state)
            return

        state["status"] = "ARMED"
        state["entry_status"] = "ACCEPTED"
        state["entry_accepted_utc_ms"] = utc_ms()
        await self._persist_state(signal_id, state)

        armed = await self.redis.get_json(f"armed:{signal_id}")
        if isinstance(armed, dict):
            armed["entry_status"] = "ACCEPTED"
            armed["entry_accepted"] = True
            armed["entry_denied"] = False
            expires_at = int(armed.get("expires_at_utc_ms") or utc_ms() + 60_000)
            await self.redis.save_armed(signal_id, armed, expires_at)

        self._log(
            f"entry accepted signal_id={signal_id} symbol={state.get('symbol')} client_order_id={client_id}"
        )

    async def _on_order_rejected_async(self, event: Any) -> None:
        client_id = self._event_client_id(event)
        if not client_id:
            return

        signal_id = await self._signal_id_from_client_id(client_id)
        if not signal_id:
            return

        state = await self.redis.get_json(self._state_key(signal_id))
        if not state:
            return

        error_text = self._event_reason(event)
        entry_id = str(state.get("entry_client_id", ""))
        if client_id == entry_id:
            state["status"] = "ENTRY_DENIED"
            state["entry_status"] = "DENIED"
            state["entry_denied"] = True
            state["error"] = error_text or "entry_rejected"
            await self.redis.remove_armed(signal_id)
            await self._persist_state(signal_id, state)
            self._log(
                f"entry rejected signal_id={signal_id} client_order_id={client_id} err={state.get('error')}"
            )
            self._audit(
                {
                    "action": "arm_failed",
                    "signal_id": signal_id,
                    "symbol": state.get("symbol"),
                    "details": {"client_order_id": client_id, "error": state.get("error")},
                }
            )
            return

        # Exit reject triggers a repair attempt via watchdog unless this is a duplicate id.
        role = self._exit_role_from_state(state, client_id)
        if role is not None:
            reason_text = error_text or ""
            if self._is_duplicate_client_id_error(str(reason_text)):
                exit_state = await self._load_exit_state(signal_id, state)
                exit_state[f"{role}_status"] = "assumed_existing"
                exit_state["last_attempt_ts"] = utc_ms()
                exit_state["attempts"] = int(exit_state.get("attempts", 0) or 0) + 1
                exit_state["duplicate_recent_until_ts"] = (
                    utc_ms() + max(5, int(self.cfg.exit_repair_min_interval_sec)) * 1000
                )
                await self._persist_exit_state(signal_id, exit_state)
                self._log(
                    f"exit duplicate assumed existing signal_id={signal_id} client_order_id={client_id}"
                )
                return
            exit_state = await self._load_exit_state(signal_id, state)
            exit_state[f"{role}_status"] = "rejected"
            exit_state["last_attempt_ts"] = utc_ms()
            exit_state["attempts"] = int(exit_state.get("attempts", 0) or 0) + 1
            await self._persist_exit_state(signal_id, exit_state)

        state["status"] = "EXIT_REJECTED"
        state["last_rejected_client_id"] = client_id
        state["error"] = error_text or "exit_rejected"
        await self._persist_state(signal_id, state)
        self._log(
            f"exit rejected signal_id={signal_id} client_order_id={client_id} err={state.get('error')}"
        )

    async def _attach_exits_for_signal(
        self,
        signal_id: str,
        state: dict[str, Any],
        repair_mode: bool = False,
    ) -> dict[str, int]:
        event_data = state.get("event")
        if not isinstance(event_data, dict):
            self._log(f"attach exits skip signal_id={signal_id} reason=missing_event")
            return {"missing": 0, "repaired": 0, "open_orders_count": 0}

        event = SignalEventV1.model_validate(event_data)
        symbol = event.symbol.upper()
        pos_amt = await self._symbol_position_amt(symbol)
        if abs(pos_amt) <= 1e-12:
            self._log(f"attach exits skip signal_id={signal_id} symbol={symbol} reason=no_position")
            return {"missing": 0, "repaired": 0, "open_orders_count": 0}

        plan_raw = state.get("plan") if isinstance(state.get("plan"), dict) else {}
        tick = str(plan_raw.get("tick_size", "0.0001"))
        step = str(plan_raw.get("qty_step", "0.001"))

        qty = _to_decimal(floor_to_step(abs(pos_amt), step))
        if qty <= 0:
            self._log(f"attach exits skip signal_id={signal_id} symbol={symbol} reason=qty_zero")
            return {"missing": 0, "repaired": 0, "open_orders_count": 0}

        entry_fill = float(state.get("entry_fill_price") or 0.0)
        if entry_fill <= 0:
            entry_fill = await self.rest.ticker_price(symbol)
        if entry_fill <= 0:
            self._log(f"attach exits skip signal_id={signal_id} symbol={symbol} reason=invalid_entry_fill")
            return {"missing": 0, "repaired": 0, "open_orders_count": 0}

        sl_price, tp_price = self._entry_based_exit_prices(
            direction=event.direction,
            entry_price=entry_fill,
            sl_pct=event.exits.sl_pct,
            tp_pct=event.exits.tp_pct,
            tick_size=tick,
        )

        if event.direction == "LONG":
            trail_activation = entry_fill * (1.0 + event.exits.trail_activate_pct / 100.0)
        else:
            trail_activation = entry_fill * (1.0 - event.exits.trail_activate_pct / 100.0)
        trail_price = floor_to_step(trail_activation, tick)

        side_exit = OrderSide.SELL if event.direction == "LONG" else OrderSide.BUY
        instrument_id = InstrumentId.from_str(f"{symbol}-PERP.BINANCE")

        open_ids = await self._open_client_order_ids(symbol)
        open_ids.update(self._open_client_order_ids_from_cache(symbol))
        exit_state = await self._load_exit_state(signal_id, state)
        exit_state["symbol"] = symbol
        exit_state["sl_client_id"] = str(state.get("sl_client_id", ""))
        exit_state["tr_client_id"] = str(state.get("tr_client_id", ""))
        exit_state["tp_client_id"] = str(state.get("tp_client_id", ""))
        expected: list[tuple[str, str]] = [(str(state.get("sl_client_id", "")), "sl")]
        if event.exits.enable_trailing:
            expected.append((str(state.get("tr_client_id", "")), "tr"))
        elif event.exits.enable_tp:
            expected.append((str(state.get("tp_client_id", "")), "tp"))
        for cid, _role in expected:
            if cid:
                await self._persist_client_map(cid, signal_id)

        now = utc_ms()
        min_interval_ms = max(1, int(self.cfg.exit_repair_min_interval_sec)) * 1000
        last_attempt_ts = int(exit_state.get("last_attempt_ts", 0) or 0)
        if repair_mode and last_attempt_ts > 0 and (now - last_attempt_ts) < min_interval_ms:
            await self._persist_exit_state(signal_id, exit_state)
            self._log(
                f"attach exits skip signal_id={signal_id} symbol={symbol} reason=repair_backoff "
                f"retry_in_ms={min_interval_ms - (now - last_attempt_ts)}"
            )
            return {"missing": 0, "repaired": 0, "open_orders_count": len(open_ids)}

        for cid, role in expected:
            if cid and cid in open_ids:
                exit_state[f"{role}_status"] = "open"

        missing: list[tuple[str, str]] = []
        for cid, role in expected:
            if not cid:
                continue
            status = str(exit_state.get(f"{role}_status", "unknown")).lower()
            duplicate_until = int(exit_state.get("duplicate_recent_until_ts", 0) or 0)
            if cid in open_ids:
                continue
            if cid in self._exit_submitted:
                continue
            if status in {"submitted", "open", "filled", "assumed_existing", "already_submitted"}:
                continue
            if duplicate_until > now:
                continue
            missing.append((cid, role))

        if not missing:
            await self._persist_exit_state(signal_id, exit_state)
            self._log(f"attach exits skip signal_id={signal_id} symbol={symbol} reason=already_present")
            return {"missing": 0, "repaired": 0, "open_orders_count": len(open_ids)}

        if self.cfg.dry_run:
            await self._persist_exit_state(signal_id, exit_state)
            self._log(
                f"would attach exits signal_id={signal_id} symbol={symbol} missing={[r for _, r in missing]} qty={qty}"
            )
            return {"missing": len(missing), "repaired": 0, "open_orders_count": len(open_ids)}

        placed_ids: list[str] = []
        for cid, role in missing:
            try:
                exit_state["last_attempt_ts"] = utc_ms()
                exit_state["attempts"] = int(exit_state.get("attempts", 0) or 0) + 1
                exit_state[f"{role}_status"] = "submitted"
                if role == "sl":
                    order = self._order_factory_call(
                        "stop_market",
                        instrument_id=instrument_id,
                        order_side=side_exit,
                        quantity=self._mk_qty(_to_decimal_str(qty)),
                        trigger_price=self._mk_price(sl_price),
                        trigger_type=self._trigger_type(event.exits.working_type),
                        reduce_only=True,
                        client_order_id=self._mk_client_id(cid),
                        time_in_force=TimeInForce.GTC,
                    )
                    self.submit_order(order)
                    placed_ids.append(cid)
                    self._exit_submitted.add(cid)
                elif role == "tp":
                    order = self._order_factory_call(
                        "market_if_touched",
                        instrument_id=instrument_id,
                        order_side=side_exit,
                        quantity=self._mk_qty(_to_decimal_str(qty)),
                        trigger_price=self._mk_price(tp_price),
                        trigger_type=self._trigger_type(event.exits.working_type),
                        reduce_only=True,
                        client_order_id=self._mk_client_id(cid),
                        time_in_force=TimeInForce.GTC,
                    )
                    self.submit_order(order)
                    placed_ids.append(cid)
                    self._exit_submitted.add(cid)
                elif role == "tr":
                    callback_rate_pct = float(event.exits.trail_callback_rate)
                    callback_rate_pct = min(10.0, max(0.1, callback_rate_pct))
                    trailing_offset = callback_rate_pct * 100.0  # pct -> bps
                    reference_px = entry_fill
                    try:
                        if str(event.exits.working_type or "MARK_PRICE").upper() == "MARK_PRICE":
                            premium = await self.rest.premium_index(symbol)
                            if isinstance(premium, dict):
                                reference_px = float(premium.get("markPrice", reference_px) or reference_px)
                        else:
                            reference_px = float(await self.rest.ticker_price(symbol) or reference_px)
                    except Exception:
                        pass
                    tick_f = max(1e-12, float(_to_decimal(tick)))
                    epsilon = max(tick_f, abs(reference_px) * 0.001)
                    activation = float(trail_price)
                    if event.direction == "LONG":
                        activation = max(activation, reference_px + epsilon)
                    else:
                        activation = min(activation, max(tick_f, reference_px - epsilon))
                    activation_q = str(floor_to_step(activation, tick))
                    kwargs = {
                        "instrument_id": instrument_id,
                        "order_side": side_exit,
                        "quantity": self._mk_qty(_to_decimal_str(qty)),
                        "activation_price": self._mk_price(activation_q),
                        "callback_rate": callback_rate_pct,
                        "trigger_type": self._trigger_type("MARK_PRICE"),
                        "price_protect": True,
                        "reduce_only": True,
                        "client_order_id": self._mk_client_id(cid),
                        "time_in_force": TimeInForce.GTC,
                        "trailing_offset": trailing_offset,
                    }
                    if TrailingOffsetType is not None:
                        kwargs["trailing_offset_type"] = getattr(
                            TrailingOffsetType,
                            "BASIS_POINTS",
                            getattr(TrailingOffsetType, "PRICE", None),
                        )
                    order = self._order_factory_call("trailing_stop_market", **kwargs)
                    self.submit_order(order)
                    placed_ids.append(cid)
                    self._exit_submitted.add(cid)
            except Exception as exc:
                err = str(exc)
                if self._is_duplicate_client_id_error(err):
                    exit_state[f"{role}_status"] = "assumed_existing"
                    exit_state["duplicate_recent_until_ts"] = (
                        utc_ms() + max(5, int(self.cfg.exit_repair_min_interval_sec)) * 1000
                    )
                    self._log(
                        f"exit duplicate assumed existing signal_id={signal_id} client_order_id={cid}"
                    )
                    continue
                if role == "tr" and ("INVALID_TRIGGER_PRICE" in err or "activation" in err.lower()):
                    self._log(
                        "attach trailing validation failed "
                        f"signal_id={signal_id} symbol={symbol} client_order_id={cid} "
                        f"hint=use activation_price+callback_rate err={err}"
                    )
                exit_state[f"{role}_status"] = "failed"
                self._log(
                    f"attach exits failed signal_id={signal_id} symbol={symbol} role={role} client_order_id={cid} err={exc}"
                )
                self.health.mark_error(str(exc))

        if placed_ids:
            state["status"] = "EXITS_ATTACHED"
            state["exit_attached_utc_ms"] = utc_ms()
            await self._persist_state(signal_id, state)
            for cid in placed_ids:
                await self._persist_client_map(cid, signal_id)
            self._log(
                f"attach exits signal_id={signal_id} symbol={symbol} placed={placed_ids} qty={_to_decimal_str(qty)}"
            )
            self._audit(
                {
                    "action": "attach_exits",
                    "signal_id": signal_id,
                    "symbol": symbol,
                    "details": {
                        "placed_client_ids": placed_ids,
                        "qty": _to_decimal_str(qty),
                        "sl_price": sl_price,
                        "tp_price": tp_price,
                        "trail_price": trail_price,
                    },
                }
            )
        await self._persist_exit_state(signal_id, exit_state)
        return {"missing": len(missing), "repaired": len(placed_ids), "open_orders_count": len(open_ids)}

    async def _cancel_expired_arms(self) -> int:
        canceled_count = 0
        due = await self.redis.due_armed(utc_ms(), limit=100)
        for signal_id in due:
            record = await self.redis.get_json(f"armed:{signal_id}")
            if not record:
                await self.redis.remove_armed(signal_id)
                continue

            entry_client_id = str(record.get("entry_client_id", "")).strip()
            symbol = str(record.get("symbol", "")).upper()
            if not entry_client_id or not symbol:
                await self.redis.remove_armed(signal_id)
                self._log(f"expired arm skip signal_id={signal_id} reason=missing_identifiers")
                continue

            state = await self.redis.get_json(self._state_key(signal_id)) or {}
            state_status = str(state.get("status", "")).upper()
            entry_status = str(record.get("entry_status", "")).upper()
            entry_accepted = bool(record.get("entry_accepted", False))
            entry_denied = bool(record.get("entry_denied", False))

            status = "UNKNOWN"
            if self.cfg.dry_run:
                status = "DRY_RUN"
                self._log(f"would cancel expired entry signal_id={signal_id} client_order_id={entry_client_id}")
            else:
                if entry_denied or entry_status in {"DENIED", "REJECTED"} or state_status in {"ENTRY_DENIED", "ARM_FAILED"}:
                    status = "SKIP_DENIED_LOCAL"
                    self._log(
                        f"expired cancel skip signal_id={signal_id} symbol={symbol} "
                        f"client_order_id={entry_client_id} reason=denied_local"
                    )
                else:
                    if not entry_accepted:
                        exists = await self._entry_exists_externally(symbol, entry_client_id)
                        if not exists:
                            status = "SKIP_NOT_ACCEPTED"
                            self._log(
                                f"expired cancel skip signal_id={signal_id} symbol={symbol} "
                                f"client_order_id={entry_client_id} reason=not_accepted"
                            )
                            await self.redis.remove_armed(signal_id)
                            state["status"] = "ENTRY_EXPIRED"
                            state["expired_cancel_status"] = status
                            state["expired_cancel_utc_ms"] = utc_ms()
                            await self._persist_state(signal_id, state)
                            self._audit(
                                {
                                    "action": "entry_expiry_cancel",
                                    "signal_id": signal_id,
                                    "symbol": symbol,
                                    "details": {
                                        "status": status,
                                        "entry_client_order_id": entry_client_id,
                                    },
                                }
                            )
                            continue

                    cancel_result = await self._cancel_standard_order(
                        symbol=symbol,
                        client_id=entry_client_id,
                    )
                    if not bool(cancel_result.get("ok")):
                        resp = cancel_result.get("response")
                        if self._is_unknown_order_error(resp):
                            status = "CANCELED_IDEMPOTENT_UNKNOWN"
                            canceled_count += 1
                            if signal_id not in self._cancel_unknown_seen:
                                self._cancel_unknown_seen.add(signal_id)
                                code = self._extract_binance_error_code(resp)
                                code_text = f" code={code}" if code is not None else ""
                                self._log(
                                    f"expired cancel already gone signal_id={signal_id} "
                                    f"symbol={symbol} client_order_id={entry_client_id}{code_text}"
                                )
                        else:
                            status = "CANCEL_FAILED"
                            self._log(
                                f"expired cancel failed signal_id={signal_id} symbol={symbol} "
                                f"client_order_id={entry_client_id} err={resp}"
                            )
                    else:
                        status = "CANCELED"
                        canceled_count += 1
                        self._log(
                            f"expired cancel ok signal_id={signal_id} symbol={symbol} client_order_id={entry_client_id}"
                        )

            await self.redis.remove_armed(signal_id)
            state["status"] = "ENTRY_EXPIRED"
            state["expired_cancel_status"] = status
            state["expired_cancel_utc_ms"] = utc_ms()
            await self._persist_state(signal_id, state)
            self._audit(
                {
                    "action": "entry_expiry_cancel",
                    "signal_id": signal_id,
                    "symbol": symbol,
                    "details": {
                        "status": status,
                        "entry_client_order_id": entry_client_id,
                    },
                }
            )
        return canceled_count

    async def _repair_exits_for_open_positions(self, *, max_repairs: int) -> dict[str, int]:
        summary = {
            "open_positions_count": 0,
            "open_orders_count": 0,
            "exits_missing_detected": 0,
            "exits_repaired": 0,
        }
        if self.cfg.dry_run:
            return summary
        if not self.rest.key or not self.rest.secret:
            return summary

        pr = await self.rest.position_risk()
        if isinstance(pr, dict) and pr.get("ok") is False:
            return summary

        all_open_orders = await self._effective_open_orders()
        summary["open_orders_count"] = len(all_open_orders)
        position_symbols: set[str] = set()

        for row in pr:
            try:
                symbol = str(row.get("symbol", "")).upper()
                amt = float(row.get("positionAmt", "0") or 0)
            except Exception:
                continue
            if not symbol or abs(amt) <= 1e-12:
                continue
            summary["open_positions_count"] += 1
            position_symbols.add(symbol)

            state = await self._latest_symbol_state(symbol)
            if not state:
                self._log(f"repair exits skip symbol={symbol} reason=no_state")
                continue

            signal_id = str(state.get("signal_id", ""))
            if not signal_id:
                self._log(f"repair exits skip symbol={symbol} reason=missing_signal_id")
                continue

            repair = await self._attach_exits_for_signal(signal_id, state, repair_mode=True)
            summary["exits_missing_detected"] += int(repair.get("missing", 0))
            summary["exits_repaired"] += int(repair.get("repaired", 0))
            if int(repair.get("repaired", 0)) > 0:
                self._log(
                    f"repair exits signal_id={signal_id} symbol={symbol} position_amt={amt} "
                    f"missing={repair.get('missing')} repaired={repair.get('repaired')}"
                )
            if summary["exits_repaired"] >= max(1, max_repairs):
                self._log(
                    f"repair exits reached max per cycle limit={max_repairs} "
                    f"repaired={summary['exits_repaired']}"
                )
                break

        await self._reconcile_orphan_orders(all_open_orders=all_open_orders, position_symbols=position_symbols)

        return summary

    async def _count_open_orders(self) -> int:
        return len(await self._effective_open_orders())

    async def _fetch_open_standard_orders(self, symbol: str | None = None) -> list[dict[str, Any]]:
        try:
            payload = await self.rest.open_orders(symbol)
        except Exception as exc:
            self._log(f"open orders fetch failed kind=standard symbol={symbol or '*'} err={exc}")
            return []
        if isinstance(payload, dict) and payload.get("ok") is False:
            self._log(f"open orders fetch failed kind=standard symbol={symbol or '*'} err={payload}")
            return []
        out: list[dict[str, Any]] = []
        rows = payload if isinstance(payload, list) else []
        for row in rows:
            if not isinstance(row, dict):
                continue
            out.append(
                {
                    "kind": "standard",
                    "symbol": str(row.get("symbol", "")).upper(),
                    "client_id": str(row.get("clientOrderId", "")).strip(),
                    "order_id": row.get("orderId"),
                    "ts_ms": int(row.get("updateTime", row.get("time", 0)) or 0),
                    "raw": row,
                }
            )
        return out

    async def _fetch_open_algo_orders(self, symbol: str | None = None) -> list[dict[str, Any]]:
        try:
            payload = await self.rest.open_algo_orders(symbol)
        except Exception as exc:
            self._log(f"open orders fetch failed kind=algo symbol={symbol or '*'} err={exc}")
            return []
        if isinstance(payload, dict) and payload.get("ok") is False:
            self._log(f"open orders fetch failed kind=algo symbol={symbol or '*'} err={payload}")
            return []
        rows: list[Any]
        if isinstance(payload, list):
            rows = payload
        elif isinstance(payload, dict):
            maybe = payload.get("orders")
            rows = maybe if isinstance(maybe, list) else []
        else:
            rows = []
        out: list[dict[str, Any]] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            out.append(
                {
                    "kind": "algo",
                    "symbol": str(row.get("symbol", "")).upper(),
                    "client_id": str(row.get("clientAlgoId", row.get("clientOrderId", ""))).strip(),
                    "algo_id": row.get("algoId", row.get("orderId")),
                    "ts_ms": int(row.get("updateTime", row.get("time", 0)) or 0),
                    "raw": row,
                }
            )
        return out

    async def _effective_open_orders(self, symbol: str | None = None) -> list[dict[str, Any]]:
        standard = await self._fetch_open_standard_orders(symbol)
        algo = await self._fetch_open_algo_orders(symbol)
        return standard + algo

    def _binance_error_code_message(self, payload: Any) -> tuple[int | None, str]:
        if not isinstance(payload, dict):
            return None, str(payload)
        err = payload.get("error")
        if isinstance(err, dict):
            try:
                code = int(err.get("code", 0) or 0)
            except Exception:
                code = None
            msg = str(err.get("msg", ""))
            return code, msg
        return None, str(payload)

    def _is_not_found_cancel_error(self, payload: Any) -> bool:
        code, msg = self._binance_error_code_message(payload)
        if code in {-2011, -2013}:
            return True
        text = (msg or "").lower()
        return "order does not exist" in text or "unknown order" in text

    async def _cancel_standard_order(
        self,
        *,
        symbol: str,
        client_id: str | None = None,
        order_id: int | None = None,
    ) -> dict[str, Any]:
        resp = await self.rest.cancel_order(symbol=symbol, orig_client_order_id=client_id, order_id=order_id)
        if isinstance(resp, dict) and resp.get("ok") is False:
            if self._is_not_found_cancel_error(resp):
                self._log(
                    f"cancel standard idempotent already_gone symbol={symbol} "
                    f"client_id={client_id} order_id={order_id}"
                )
                return {"status": "ALREADY_GONE", "ok": True, "response": resp}
            return {"status": "FAILED", "ok": False, "response": resp}
        return {"status": "CANCELED", "ok": True, "response": resp}

    async def _cancel_algo_order(
        self,
        *,
        symbol: str,
        client_algo_id: str | None = None,
        algo_id: int | None = None,
    ) -> dict[str, Any]:
        resp = await self.rest.cancel_algo_order(algo_id=algo_id, client_algo_id=client_algo_id)
        if isinstance(resp, dict) and resp.get("ok") is False:
            if self._is_not_found_cancel_error(resp):
                self._log(
                    f"cancel algo idempotent already_gone symbol={symbol} "
                    f"client_algo_id={client_algo_id} algo_id={algo_id}"
                )
                return {"status": "ALREADY_GONE", "ok": True, "response": resp}
            return {"status": "FAILED", "ok": False, "response": resp}
        return {"status": "CANCELED", "ok": True, "response": resp}

    async def _reconcile_orphan_orders(self, *, all_open_orders: list[dict[str, Any]], position_symbols: set[str]) -> None:
        now = utc_ms()
        ttl_ms = max(1, int(self.cfg.oms_ttl_sec)) * 1000
        for row in all_open_orders:
            kind = str(row.get("kind", ""))
            symbol = str(row.get("symbol", "")).upper()
            client_id = str(row.get("client_id", "")).strip()
            if not symbol or not client_id:
                continue
            if not client_id.startswith("phf-"):
                continue
            if symbol in position_symbols:
                continue
            if client_id in self._orphan_cancelled_ids:
                continue
            ts_ms = int(row.get("ts_ms", 0) or 0)
            stale = (ts_ms <= 0) or ((now - ts_ms) >= ttl_ms)
            if not stale:
                continue
            if kind == "algo":
                algo_id_value = row.get("algo_id")
                algo_id: int | None = None
                if algo_id_value is not None and str(algo_id_value).strip():
                    try:
                        algo_id = int(str(algo_id_value))
                    except Exception:
                        algo_id = None
                out = await self._cancel_algo_order(
                    symbol=symbol,
                    client_algo_id=client_id,
                    algo_id=algo_id,
                )
            else:
                order_id_value = row.get("order_id")
                order_id: int | None = None
                if order_id_value is not None and str(order_id_value).strip():
                    try:
                        order_id = int(str(order_id_value))
                    except Exception:
                        order_id = None
                out = await self._cancel_standard_order(
                    symbol=symbol,
                    client_id=client_id,
                    order_id=order_id,
                )
            if bool(out.get("ok")):
                self._orphan_cancelled_ids.add(client_id)
                self._log(f"reconcile orphan canceled kind={kind} symbol={symbol} client_order_id={client_id}")

    async def _cancel_all_symbol_orders(self, symbol: str) -> dict[str, int]:
        canceled = 0
        failed = 0
        for row in await self._effective_open_orders(symbol):
            kind = str(row.get("kind", "standard"))
            client_id = str(row.get("client_id", "")).strip() or None
            if kind == "algo":
                algo_id_raw = row.get("algo_id")
                algo_id: int | None = None
                if algo_id_raw is not None and str(algo_id_raw).strip():
                    try:
                        algo_id = int(str(algo_id_raw))
                    except Exception:
                        algo_id = None
                out = await self._cancel_algo_order(symbol=symbol, client_algo_id=client_id, algo_id=algo_id)
            else:
                order_id_raw = row.get("order_id")
                order_id: int | None = None
                if order_id_raw is not None and str(order_id_raw).strip():
                    try:
                        order_id = int(str(order_id_raw))
                    except Exception:
                        order_id = None
                out = await self._cancel_standard_order(symbol=symbol, client_id=client_id, order_id=order_id)
            if bool(out.get("ok")):
                canceled += 1
            else:
                failed += 1
        return {"canceled": canceled, "failed": failed}

    async def _latest_symbol_state(self, symbol: str) -> dict[str, Any] | None:
        key = f"oms:symbol:last:{symbol.upper()}"
        row = await self.redis.get_json(key)
        if not row:
            return None
        signal_id = str(row.get("signal_id", "")).strip()
        if not signal_id:
            return None
        state = await self.redis.get_json(self._state_key(signal_id))
        if not state:
            return None
        state = dict(state)
        state.setdefault("signal_id", signal_id)
        return state

    async def _open_client_order_ids(self, symbol: str) -> set[str]:
        out: set[str] = set()
        try:
            orders = await self.rest.open_orders(symbol)
            if isinstance(orders, dict) and orders.get("ok") is False:
                orders = []
            if isinstance(orders, list):
                for row in orders:
                    if not isinstance(row, dict):
                        continue
                    cid = str(row.get("clientOrderId", "")).strip()
                    if cid:
                        out.add(cid)
        except Exception:
            pass
        try:
            algo_orders = await self.rest.open_algo_orders(symbol)
            if isinstance(algo_orders, dict) and algo_orders.get("ok") is False:
                algo_orders = []
            rows: list[Any]
            if isinstance(algo_orders, list):
                rows = algo_orders
            elif isinstance(algo_orders, dict):
                maybe = algo_orders.get("orders")
                rows = maybe if isinstance(maybe, list) else []
            else:
                rows = []
            for row in rows:
                if not isinstance(row, dict):
                    continue
                cid = str(row.get("clientAlgoId", row.get("clientOrderId", ""))).strip()
                if cid:
                    out.add(cid)
        except Exception:
            pass
        return out

    def _open_client_order_ids_from_cache(self, symbol: str) -> set[str]:
        out: set[str] = set()
        try:
            cache = getattr(self, "cache", None)
        except Exception:
            return out
        if cache is None:
            return out
        for name in ("orders_open", "open_orders", "orders"):
            getter = getattr(cache, name, None)
            if getter is None:
                continue
            try:
                rows = getter() if callable(getter) else getter
            except Exception:
                continue
            if rows is None:
                continue
            if isinstance(rows, dict):
                values = list(rows.values())
            else:
                try:
                    values = list(rows)
                except Exception:
                    continue
            symbol_upper = symbol.upper()
            for row in values:
                if row is None:
                    continue
                row_symbol = ""
                for skey in ("symbol",):
                    sval = getattr(row, skey, None)
                    if sval:
                        row_symbol = str(sval).upper()
                        break
                if not row_symbol:
                    iid = getattr(row, "instrument_id", None)
                    if iid is not None:
                        row_symbol = str(iid).upper().split("-PERP")[0]
                if row_symbol and row_symbol != symbol_upper:
                    continue
                cid = getattr(row, "client_order_id", None)
                if cid is None:
                    cid = getattr(row, "clientOrderId", None)
                if cid is not None:
                    cid_text = str(cid).strip()
                    if cid_text:
                        out.add(cid_text)
        return out

    async def _persist_state(self, signal_id: str, data: dict[str, Any]) -> None:
        payload = dict(data)
        payload.setdefault("signal_id", signal_id)
        payload.setdefault("updated_utc_ms", utc_ms())
        await self.redis.set_json(self._state_key(signal_id), payload, ex=self.cfg.idempotency_ttl_sec)
        symbol = str(payload.get("symbol", "")).upper()
        if symbol:
            await self.redis.set_json(
                f"oms:symbol:last:{symbol}",
                {"signal_id": signal_id, "updated_utc_ms": utc_ms()},
                ex=self.cfg.idempotency_ttl_sec,
            )

    async def _persist_client_map(self, client_id: str, signal_id: str) -> None:
        if not client_id:
            return
        self._local_order_map[client_id] = signal_id
        await self.redis.set_json(
            f"oms:coid:{client_id}",
            {"signal_id": signal_id, "updated_utc_ms": utc_ms()},
            ex=self.cfg.idempotency_ttl_sec,
        )

    async def _signal_id_from_client_id(self, client_id: str) -> str | None:
        if client_id in self._local_order_map:
            return self._local_order_map[client_id]
        row = await self.redis.get_json(f"oms:coid:{client_id}")
        if row and row.get("signal_id"):
            sid = str(row["signal_id"])
            self._local_order_map[client_id] = sid
            return sid
        return None

    def _state_key(self, signal_id: str) -> str:
        return f"oms:state:{signal_id}"

    def _exit_state_key(self, signal_id: str) -> str:
        return f"phf:exit_state:{signal_id}"

    async def _load_exit_state(self, signal_id: str, state: dict[str, Any]) -> dict[str, Any]:
        now = utc_ms()
        loaded = await self.redis.get_json(self._exit_state_key(signal_id))
        payload = dict(loaded) if isinstance(loaded, dict) else {}
        payload.setdefault("signal_id", signal_id)
        payload.setdefault("symbol", str(state.get("symbol", "")).upper())
        payload.setdefault("sl_client_id", str(state.get("sl_client_id", "")))
        payload.setdefault("tr_client_id", str(state.get("tr_client_id", "")))
        payload.setdefault("tp_client_id", str(state.get("tp_client_id", "")))
        payload.setdefault("sl_status", "unknown")
        payload.setdefault("tr_status", "unknown")
        payload.setdefault("tp_status", "unknown")
        payload.setdefault("last_attempt_ts", 0)
        payload.setdefault("created_ts", now)
        payload.setdefault("attempts", 0)
        return payload

    async def _persist_exit_state(self, signal_id: str, payload: dict[str, Any]) -> None:
        out = dict(payload)
        out["signal_id"] = signal_id
        out["updated_ts"] = utc_ms()
        await self.redis.set_json(
            self._exit_state_key(signal_id),
            out,
            ex=self.cfg.exit_state_ttl_sec,
        )

    def _is_duplicate_client_id_error(self, reason: str) -> bool:
        text = (reason or "").lower()
        return "duplicate clientorderid" in text or "duplicate client_order_id" in text

    def _exit_role_from_state(self, state: dict[str, Any], client_id: str) -> str | None:
        if not client_id:
            return None
        if client_id == str(state.get("sl_client_id", "")):
            return "sl"
        if client_id == str(state.get("tr_client_id", "")):
            return "tr"
        if client_id == str(state.get("tp_client_id", "")):
            return "tp"
        return None

    def _event_client_id(self, event: Any) -> str:
        for key in ("client_order_id", "clientOrderId"):
            value = getattr(event, key, None)
            if value is not None:
                out = str(value).strip()
                if out:
                    return out
        for key in ("order", "order_snapshot"):
            value = getattr(event, key, None)
            if value is not None:
                try:
                    for sub in ("client_order_id", "clientOrderId"):
                        sv = getattr(value, sub, None)
                        if sv is not None:
                            out = str(sv).strip()
                            if out:
                                return out
                except Exception:
                    pass
        return ""

    def _event_reason(self, event: Any) -> str:
        for key in ("reason", "message", "msg", "error"):
            value = getattr(event, key, None)
            if value:
                return str(value)
        return ""

    def _event_fill_price(self, event: Any) -> float:
        for key in ("last_px", "last_price", "fill_price", "price", "avg_px", "avg_price"):
            value = getattr(event, key, None)
            if value is None:
                continue
            try:
                out = float(value)
                if out > 0:
                    return out
            except Exception:
                continue
        for key in ("order", "order_snapshot"):
            obj = getattr(event, key, None)
            if obj is None:
                continue
            for sub in ("avg_px", "avg_price", "last_px", "price"):
                value = getattr(obj, sub, None)
                if value is None:
                    continue
                try:
                    out = float(value)
                    if out > 0:
                        return out
                except Exception:
                    continue
        return 0.0

    def _plan_to_dict(self, plan: SignalPlan) -> dict[str, Any]:
        return {
            "symbol": plan.symbol,
            "instrument_id": plan.instrument_id,
            "direction": plan.direction,
            "side_entry": plan.side_entry,
            "side_exit": plan.side_exit,
            "qty_raw": plan.qty_raw,
            "qty_rounded": plan.qty_rounded,
            "qty_step": plan.qty_step,
            "min_qty": plan.min_qty,
            "tick_size": plan.tick_size,
            "trigger_raw": plan.trigger_raw,
            "trigger_rounded": plan.trigger_rounded,
            "trigger_reference": plan.trigger_reference,
            "trigger_gap_ticks": plan.trigger_gap_ticks,
            "notional_usdt": plan.notional_usdt,
            "expires_at_utc_ms": plan.expires_at_utc_ms,
            "working_type": plan.working_type,
            "entry_client_id": plan.entry_client_id,
            "sl_client_id": plan.sl_client_id,
            "tp_client_id": plan.tp_client_id,
            "tr_client_id": plan.tr_client_id,
        }

    def _trigger_type(self, working_type: str) -> Any:
        wt = (working_type or "MARK_PRICE").strip().upper()
        if wt == "MARK_PRICE" and hasattr(TriggerType, "MARK_PRICE"):
            return getattr(TriggerType, "MARK_PRICE")
        if hasattr(TriggerType, "LAST_PRICE"):
            return getattr(TriggerType, "LAST_PRICE")
        return list(TriggerType)[0]

    def _mk_client_id(self, value: str) -> ClientOrderId:
        try:
            return ClientOrderId(value)
        except Exception:
            return ClientOrderId.from_str(value)

    def _mk_price(self, value: str) -> Price:
        try:
            return Price.from_str(value)
        except Exception:
            return Price(float(value))

    def _mk_qty(self, value: str) -> Quantity:
        try:
            return Quantity.from_str(value)
        except Exception:
            return Quantity(float(value))

    def _expire_dt(self, expires_at_utc_ms: int) -> datetime | None:
        if expires_at_utc_ms <= 0:
            return None
        dt = datetime.fromtimestamp(expires_at_utc_ms / 1000.0, tz=timezone.utc)
        now = datetime.now(tz=timezone.utc)
        if dt <= now:
            return now
        return dt

    def _order_factory_call(self, method: str, **kwargs: Any) -> Any:
        fn = getattr(self.order_factory, method)
        sig = inspect.signature(fn)
        filtered = {k: v for k, v in kwargs.items() if k in sig.parameters and v is not None}
        return fn(**filtered)

    def _entry_based_exit_prices(
        self,
        *,
        direction: str,
        entry_price: float,
        sl_pct: float,
        tp_pct: float,
        tick_size: str,
    ) -> tuple[str, str]:
        e = _to_decimal(entry_price)
        if direction == "LONG":
            sl = e * (Decimal("1") - _to_decimal(sl_pct) / Decimal("100"))
            tp = e * (Decimal("1") + _to_decimal(tp_pct) / Decimal("100"))
        else:
            sl = e * (Decimal("1") + _to_decimal(sl_pct) / Decimal("100"))
            tp = e * (Decimal("1") - _to_decimal(tp_pct) / Decimal("100"))
        tick = _to_decimal(tick_size)
        if tick > 0:
            sl = _to_decimal(floor_to_step(sl, tick))
            tp = _to_decimal(floor_to_step(tp, tick))
        return _to_decimal_str(sl), _to_decimal_str(tp)
