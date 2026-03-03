#!/usr/bin/env python3
from __future__ import annotations

import asyncio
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
from typing import Optional

import httpx

from binance_rest import BinanceFuturesREST
from binance_rest import floor_to_step
from config import ExecutorConfig
from config import load_executor_config
from redis_queue import RedisQueue
from signal_event import SignalEventV1


def utc_ms() -> int:
    return int(time.time() * 1000)


def yyyymmdd_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d")


def fmt_decimal(value: Decimal) -> str:
    s = format(value, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


def floor_to_increment(value: Decimal, increment: Decimal) -> Decimal:
    if increment <= 0:
        return value
    units = (value / increment).to_integral_value(rounding=ROUND_DOWN)
    return units * increment


def resolve_account_type(raw: str):
    from nautilus_trader.adapters.binance.common.enums import BinanceAccountType

    key = raw.strip().lower()
    mapping = {
        "usdt_future": BinanceAccountType.USDT_FUTURES,
        "usdt_futures": BinanceAccountType.USDT_FUTURES,
        "usd_m": BinanceAccountType.USDT_FUTURES,
        "usd-m": BinanceAccountType.USDT_FUTURES,
        "coin_future": BinanceAccountType.COIN_FUTURES,
        "coin_futures": BinanceAccountType.COIN_FUTURES,
    }
    return mapping.get(key, BinanceAccountType.USDT_FUTURES)


def resolve_live_credentials(cfg: ExecutorConfig) -> tuple[str, str]:
    if cfg.futures_testnet:
        api_key = cfg.futures_testnet_api_key or cfg.api_key
        api_secret = cfg.futures_testnet_api_secret or cfg.api_secret
    else:
        api_key = cfg.api_key
        api_secret = cfg.api_secret
    return api_key.strip(), api_secret.strip()


def ensure_parent(path: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)


def debug_rounding_enabled() -> bool:
    return os.getenv("DEBUG_ROUNDING", "0").strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class RiskGateResult:
    passed: bool
    reason: str


class NautilusExecutionBridge:
    def __init__(self, cfg: ExecutorConfig, rest: BinanceFuturesREST) -> None:
        self.cfg = cfg
        self.rest = rest
        self.nautilus_ready = False
        self.loaded_symbols: set[str] = set()

        self.clock = None
        self.market = None
        self.account = None
        self.instrument_provider = None

    async def initialize(self) -> None:
        if self.cfg.exec_engine != "nautilus":
            return
        try:
            from nautilus_trader.adapters.binance.common.urls import get_http_base_url
            from nautilus_trader.adapters.binance.futures.http.account import BinanceFuturesAccountHttpAPI
            from nautilus_trader.adapters.binance.futures.http.market import BinanceFuturesMarketHttpAPI
            from nautilus_trader.adapters.binance.futures.providers import BinanceFuturesInstrumentProvider
            from nautilus_trader.adapters.binance.http.client import BinanceHttpClient
            from nautilus_trader.common.component import LiveClock

            account_type = resolve_account_type(self.cfg.account_type_raw)
            api_key, api_secret = resolve_live_credentials(self.cfg)
            base_url = os.getenv("BINANCE_BASE_URL_HTTP", "").strip() or get_http_base_url(
                account_type=account_type,
                is_testnet=self.cfg.futures_testnet,
                is_us=False,
            )

            # For dry-run, keep client public-only.
            if self.cfg.dry_run:
                api_key = ""
                api_secret = ""

            self.clock = LiveClock()
            client = BinanceHttpClient(
                clock=self.clock,
                api_key=api_key or None,
                api_secret=api_secret or None,
                base_url=base_url,
            )
            self.market = BinanceFuturesMarketHttpAPI(client=client, account_type=account_type)
            self.account = BinanceFuturesAccountHttpAPI(client=client, clock=self.clock, account_type=account_type)
            self.instrument_provider = BinanceFuturesInstrumentProvider(
                client=client,
                clock=self.clock,
                account_type=account_type,
            )
            self.nautilus_ready = True
        except Exception as exc:
            self.nautilus_ready = False
            self.account = None
            self.market = None
            self.instrument_provider = None
            print(
                f"[executor] nautilus init failed, using REST fallback only err={exc}",
                flush=True,
            )

    async def _load_instrument(self, symbol: str):
        from nautilus_trader.model.identifiers import InstrumentId

        if not self.nautilus_ready:
            raise RuntimeError("nautilus bridge not initialized")

        native = symbol.upper().strip()
        instrument_id = InstrumentId.from_str(f"{native}-PERP.BINANCE")

        if native not in self.loaded_symbols:
            await self.instrument_provider.load_async(instrument_id)
            self.loaded_symbols.add(native)

        instrument = self.instrument_provider.find(instrument_id)
        if instrument is None:
            raise RuntimeError(f"instrument not found: {instrument_id}")
        return instrument, instrument_id

    async def quantity_plan(self, signal: SignalEventV1) -> dict[str, Any]:
        symbol = signal.symbol.upper()

        if self.nautilus_ready:
            instrument, instrument_id = await self._load_instrument(symbol)
            last_price = Decimal(str(await self.rest.ticker_price(symbol)))
            size_increment = Decimal(str(instrument.size_increment))
            min_quantity = Decimal(str(instrument.min_quantity or "0"))
            price_increment = Decimal(str(instrument.price_increment))
            instrument_id_s = str(instrument_id)
        else:
            exch = await self.rest.exchange_info()
            info_map = {s.get("symbol", "").upper(): s for s in exch.get("symbols", []) if isinstance(s, dict)}
            info = info_map.get(symbol)
            if not info:
                raise RuntimeError(f"symbol not in exchange info: {symbol}")
            filters = info.get("filters", [])
            lot = {}
            pf = {}
            for f in filters:
                if not isinstance(f, dict):
                    continue
                ft = f.get("filterType")
                if ft in ("LOT_SIZE", "MARKET_LOT_SIZE") and not lot:
                    lot = f
                if ft == "PRICE_FILTER":
                    pf = f
            size_increment = Decimal(str(lot.get("stepSize", "0.001")))
            min_quantity = Decimal(str(lot.get("minQty", "0")))
            price_increment = Decimal(str(pf.get("tickSize", "0.0001")))
            last_price = Decimal(str(await self.rest.ticker_price(symbol)))
            instrument_id_s = f"{symbol}-PERP.BINANCE"

        qty_raw = Decimal(str(signal.notional_usdt)) / last_price
        qty = floor_to_increment(qty_raw, size_increment)
        qty_s = fmt_decimal(qty)
        qty_below_min = qty < min_quantity

        return {
            "symbol": symbol,
            "instrument_id": instrument_id_s,
            "last_price": float(last_price),
            "qty_raw": float(qty_raw),
            "qty": float(qty),
            "qty_s": qty_s,
            "size_increment": str(size_increment),
            "min_quantity": str(min_quantity),
            "price_increment": str(price_increment),
            "qty_below_min": qty_below_min,
        }

    @staticmethod
    def _extract_ack_ids(payload: Any) -> tuple[str | None, str | None]:
        if payload is None:
            return None, None

        algo_id: str | None = None
        client_id: str | None = None

        if isinstance(payload, dict):
            algo_id = payload.get("algoId") or payload.get("orderId")
            client_id = payload.get("clientAlgoId") or payload.get("clientOrderId")
            data = payload.get("data")
            if isinstance(data, dict):
                algo_id = algo_id or data.get("algoId") or data.get("orderId")
                client_id = client_id or data.get("clientAlgoId") or data.get("clientOrderId")
        else:
            algo_id = getattr(payload, "algoId", None) or getattr(payload, "orderId", None)
            client_id = getattr(payload, "clientAlgoId", None) or getattr(payload, "clientOrderId", None)

        return (str(algo_id) if algo_id is not None else None, str(client_id) if client_id is not None else None)

    @staticmethod
    def _is_not_found_cancel_error(payload: Any) -> bool:
        if not isinstance(payload, dict):
            return False
        if payload.get("ok") is not False:
            return False
        err = payload.get("error")
        if not isinstance(err, dict):
            return False
        try:
            code = int(err.get("code", 0) or 0)
        except Exception:
            code = 0
        msg = str(err.get("msg", "")).lower()
        if code in {-2011, -2013}:
            return True
        return "order does not exist" in msg or "unknown order" in msg

    async def _reference_price_for_trigger(self, symbol: str, working_type: str, fallback_last_price: float) -> Decimal:
        wt = (working_type or "MARK_PRICE").strip().upper()
        if wt == "MARK_PRICE":
            data = await self.rest.premium_index(symbol)
            if isinstance(data, dict):
                mp = data.get("markPrice")
                if mp is not None:
                    return Decimal(str(mp))
        return Decimal(str(fallback_last_price))

    def _sanitize_trigger_price(
        self,
        *,
        direction: str,
        raw_trigger: str,
        reference_price: Decimal,
        tick_size: str,
    ) -> tuple[str | None, str]:
        try:
            ref = Decimal(str(reference_price))
            raw = Decimal(str(raw_trigger))
            tick = Decimal(str(tick_size))
        except (InvalidOperation, ValueError, TypeError):
            return None, "invalid_decimal_input"

        if ref <= 0:
            return None, "invalid_reference_price"
        if tick <= 0:
            return None, "invalid_tick_size"

        gap_ticks = max(1, int(self.cfg.trigger_gap_ticks))
        gap = tick * Decimal(gap_ticks)
        side = direction.upper()

        if side == "LONG":
            min_allowed = ref + gap
            target = raw if raw >= min_allowed else min_allowed
            q = Decimal(floor_to_step(target, tick))
            while q < min_allowed:
                q += tick
            return fmt_decimal(q), "ok"

        if side == "SHORT":
            max_allowed = ref - gap
            if max_allowed <= 0:
                return None, "reference_too_low_for_short"
            target = raw if raw <= max_allowed else max_allowed
            q = Decimal(floor_to_step(target, tick))
            if q > max_allowed:
                q -= tick
            if q <= 0:
                return None, "non_positive_trigger_after_quantization"
            return fmt_decimal(q), "ok"

        return None, "invalid_direction"

    async def count_open_positions(self) -> int:
        if self.cfg.dry_run:
            return 0
        if not self.rest.key or not self.rest.secret:
            return 0
        pr = await self.rest.position_risk()
        if isinstance(pr, dict) and pr.get("ok") is False:
            return 0
        count = 0
        seen: set[str] = set()
        for p in pr:
            try:
                sym = str(p.get("symbol", "")).upper()
                amt = float(p.get("positionAmt", "0") or 0)
                if abs(amt) > 1e-12 and sym not in seen:
                    seen.add(sym)
                    count += 1
            except Exception:
                continue
        return count

    async def symbol_position_amt(self, symbol: str) -> float:
        if self.cfg.dry_run:
            return 0.0
        if not self.rest.key or not self.rest.secret:
            return 0.0
        pr = await self.rest.position_risk()
        if isinstance(pr, dict) and pr.get("ok") is False:
            return 0.0
        amt = 0.0
        for p in pr:
            try:
                sym = str(p.get("symbol", "")).upper()
                if sym != symbol.upper():
                    continue
                amt += float(p.get("positionAmt", "0") or 0)
            except Exception:
                continue
        return amt

    async def place_arm_entry(self, signal: SignalEventV1) -> dict[str, Any]:
        plan = await self.quantity_plan(signal)
        symbol = signal.symbol.upper()
        side_entry = "BUY" if signal.direction == "LONG" else "SELL"

        entry_client_id = f"phf-entry-{signal.signal_id[:18]}"
        client_algo_id = entry_client_id
        size_increment = str(plan.get("size_increment", "0"))
        price_increment = str(plan.get("price_increment", "0"))
        qty_original = str(plan.get("qty_s") or plan.get("qty") or "0")
        qty_rounded = floor_to_step(qty_original, size_increment)
        trigger_raw = str(signal.entry.trigger_price)
        trigger_rounded = floor_to_step(trigger_raw, price_increment)

        plan.update(
            {
                "entry_client_id": entry_client_id,
                "client_algo_id": client_algo_id,
                "event_type": signal.event_type,
                "trigger_price": signal.entry.trigger_price,
                "trigger_price_raw": trigger_raw,
                "trigger_price_rounded": trigger_rounded,
                "qty_rounded": qty_rounded,
                "mode": signal.entry.mode,
                "working_type": signal.exits.working_type,
                "trigger_gap_ticks": self.cfg.trigger_gap_ticks,
            }
        )

        if debug_rounding_enabled():
            trigger_original = str(signal.entry.trigger_price)
            if qty_original != qty_rounded or trigger_original != trigger_rounded:
                print(
                    f"[executor][debug] rounding symbol={symbol} qty:{qty_original}->{qty_rounded} "
                    f"trigger:{trigger_original}->{trigger_rounded}",
                    flush=True,
                )

        if signal.notional_usdt < self.cfg.min_entry_notional_usdt:
            plan["engine"] = self.cfg.exec_engine
            plan["status"] = "VETO"
            plan["reason"] = "min_notional"
            plan["required_min_notional_usdt"] = self.cfg.min_entry_notional_usdt
            return plan

        if bool(plan.get("qty_below_min")):
            plan["engine"] = self.cfg.exec_engine
            plan["status"] = "ARM_FAILED"
            plan["reason"] = "qty_below_min"
            return plan

        if Decimal(qty_rounded) <= Decimal("0"):
            plan["engine"] = self.cfg.exec_engine
            plan["status"] = "ARM_FAILED"
            plan["reason"] = "qty_rounded_zero"
            return plan

        if signal.entry.mode == "STOP_MARKET":
            try:
                reference_price = await self._reference_price_for_trigger(
                    symbol=symbol,
                    working_type=signal.exits.working_type,
                    fallback_last_price=float(plan.get("last_price") or 0.0),
                )
                trigger_safe, reason = self._sanitize_trigger_price(
                    direction=signal.direction,
                    raw_trigger=trigger_rounded,
                    reference_price=reference_price,
                    tick_size=price_increment,
                )
                plan["trigger_reference_price"] = fmt_decimal(reference_price)
                if trigger_safe is None:
                    plan["engine"] = self.cfg.exec_engine
                    plan["status"] = "VETO"
                    plan["reason"] = "trigger_would_immediately_trigger"
                    plan["trigger_validation_error"] = reason
                    return plan
                trigger_rounded = trigger_safe
                plan["trigger_price_rounded"] = trigger_rounded
            except Exception as exc:
                plan["engine"] = self.cfg.exec_engine
                plan["status"] = "VETO"
                plan["reason"] = "trigger_would_immediately_trigger"
                plan["trigger_validation_error"] = str(exc)
                return plan

        if self.cfg.dry_run:
            plan["engine"] = self.cfg.exec_engine
            plan["status"] = "DRY_RUN"
            return plan

        if signal.entry.mode == "LOCAL_CONFIRM_MARKET":
            if self.cfg.exec_engine == "nautilus" and self.nautilus_ready:
                from nautilus_trader.adapters.binance.common.enums import BinanceNewOrderRespType
                from nautilus_trader.adapters.binance.common.enums import BinanceOrderSide
                from nautilus_trader.adapters.binance.common.enums import BinanceOrderType

                side = BinanceOrderSide.BUY if signal.direction == "LONG" else BinanceOrderSide.SELL
                order = await self.account.new_order(
                    symbol=symbol,
                    side=side,
                    order_type=BinanceOrderType.MARKET,
                    quantity=qty_rounded,
                    new_client_order_id=entry_client_id,
                    new_order_resp_type=BinanceNewOrderRespType.RESULT,
                )
                ack_order_id, ack_client_id = self._extract_ack_ids(order)
                if not ack_order_id and not ack_client_id:
                    plan["engine"] = "nautilus"
                    plan["status"] = "ENTRY_FAILED"
                    plan["error"] = "entry_ack_missing"
                    return plan
                plan["engine"] = "nautilus"
                if ack_order_id:
                    plan["entry_order_id"] = ack_order_id
                if ack_client_id:
                    plan["entry_client_id"] = ack_client_id
                plan["entry_fill_price"] = float(order.avgPrice or plan["last_price"])
                plan["status"] = "FILLED"
                return plan

            order = await self.rest.new_order_market(symbol, side_entry, qty_rounded, entry_client_id)
            if isinstance(order, dict) and order.get("ok") is False:
                plan["engine"] = "legacy_rest_fallback"
                plan["status"] = "ENTRY_FAILED"
                plan["error"] = order
                return plan
            ack_order_id, ack_client_id = self._extract_ack_ids(order)
            if not ack_order_id and not ack_client_id:
                plan["engine"] = "legacy_rest_fallback"
                plan["status"] = "ENTRY_FAILED"
                plan["error"] = {"reason": "entry_ack_missing", "response": order}
                return plan
            plan["engine"] = "legacy_rest_fallback"
            plan["entry_order"] = order
            if ack_order_id:
                plan["entry_order_id"] = ack_order_id
            if ack_client_id:
                plan["entry_client_id"] = ack_client_id
            plan["entry_fill_price"] = float(order.get("avgPrice", plan["last_price"])) if isinstance(order, dict) else plan["last_price"]
            plan["status"] = "FILLED"
            return plan

        algo = await self.rest.place_algo_conditional(
            symbol=symbol,
            side=side_entry,
            order_type="STOP_MARKET",
            client_algo_id=client_algo_id,
            trigger_price=trigger_rounded,
            quantity=qty_rounded,
            reduce_only=False,
            working_type=signal.exits.working_type,
        )
        if isinstance(algo, dict) and algo.get("ok") is False:
            print(
                f"[executor] arm failed signal_id={signal.signal_id} symbol={symbol} "
                f"qty_raw={qty_original} qty_q={qty_rounded} trigger_raw={trigger_raw} trigger_q={trigger_rounded} "
                f"error={algo}",
                flush=True,
            )
            plan["engine"] = "binance_algo_rest"
            plan["algo_order"] = algo
            plan["status"] = "ARM_FAILED"
            plan["error"] = algo
            return plan

        ack_algo_id, ack_client_id = self._extract_ack_ids(algo)
        if not ack_algo_id and not ack_client_id:
            print(
                f"[executor] arm failed signal_id={signal.signal_id} symbol={symbol} "
                f"qty_raw={qty_original} qty_q={qty_rounded} trigger_raw={trigger_raw} trigger_q={trigger_rounded} "
                f"error=arm_ack_missing response={algo}",
                flush=True,
            )
            plan["engine"] = "binance_algo_rest"
            plan["algo_order"] = algo
            plan["status"] = "ARM_FAILED"
            plan["error"] = {"reason": "arm_ack_missing", "response": algo}
            return plan

        plan["engine"] = "binance_algo_rest"
        plan["algo_order"] = algo
        if ack_algo_id:
            plan["algo_id"] = ack_algo_id
        if ack_client_id:
            plan["entry_client_id"] = ack_client_id
            plan["client_algo_id"] = ack_client_id
        plan["status"] = "ARMED"
        print(
            f"[executor] arm placed signal_id={signal.signal_id} symbol={symbol} "
            f"qty_raw={qty_original} qty_q={qty_rounded} trigger_raw={trigger_raw} trigger_q={trigger_rounded} "
            f"algo_id={plan.get('algo_id')} client_algo_id={plan.get('client_algo_id')}",
            flush=True,
        )
        return plan

    async def cancel_arm_entry(self, record: dict[str, Any]) -> dict[str, Any]:
        client_id = str(record.get("client_algo_id", "")).strip() or str(record.get("entry_client_id", "")).strip()
        algo_id_raw = record.get("algo_id")
        algo_id: int | None = None
        if algo_id_raw is not None and str(algo_id_raw).strip():
            try:
                algo_id = int(str(algo_id_raw))
            except Exception:
                algo_id = None
        symbol = str(record.get("symbol", "")).upper()
        engine = str(record.get("engine", "unknown"))

        if self.cfg.dry_run:
            return {
                "status": "DRY_RUN",
                "action": "cancel_arm",
                "engine": engine,
                "client_id": client_id,
                "algo_id": algo_id,
            }

        if not client_id and algo_id is None:
            return {"status": "SKIP", "reason": "missing_cancel_identifier", "engine": engine}

        resp = await self.rest.cancel_algo_order(algo_id=algo_id, client_algo_id=client_id or None)
        if isinstance(resp, dict) and resp.get("ok") is False:
            if self._is_not_found_cancel_error(resp):
                return {"status": "ALREADY_GONE", "engine": "binance_algo_rest", "response": resp, "symbol": symbol}
            return {"status": "CANCEL_FAILED", "engine": "binance_algo_rest", "response": resp, "symbol": symbol}
        return {"status": "CANCELED", "engine": "binance_algo_rest", "response": resp, "symbol": symbol}

    async def attach_protective_exits(
        self,
        *,
        signal: SignalEventV1,
        record: dict[str, Any],
        position_amt: float,
    ) -> dict[str, Any]:
        symbol = signal.symbol.upper()
        size_increment = str(record.get("size_increment", "0.001"))
        price_increment = str(record.get("price_increment", "0.0001"))

        qty_raw = abs(position_amt)
        if qty_raw <= 0:
            qty_raw = float(record.get("qty", 0.0) or 0.0)

        qty_s = floor_to_step(qty_raw, size_increment)
        qty = float(qty_s)
        if qty <= 0:
            raise RuntimeError("cannot attach exits with zero quantity")

        side_exit = "SELL" if signal.direction == "LONG" else "BUY"
        last_price = await self.rest.ticker_price(symbol)
        entry_px = float(record.get("entry_fill_price") or last_price)

        if signal.direction == "LONG":
            sl_raw = entry_px * (1.0 - signal.exits.sl_pct / 100.0)
            tp_raw = entry_px * (1.0 + signal.exits.tp_pct / 100.0)
            trail_activation_raw = max(last_price * 1.001, entry_px * (1.0 + signal.exits.trail_activate_pct / 100.0))
        else:
            sl_raw = entry_px * (1.0 + signal.exits.sl_pct / 100.0)
            tp_raw = entry_px * (1.0 - signal.exits.tp_pct / 100.0)
            trail_activation_raw = min(last_price * 0.999, entry_px * (1.0 - signal.exits.trail_activate_pct / 100.0))

        sl_s = floor_to_step(sl_raw, price_increment)
        tp_s = floor_to_step(tp_raw, price_increment)
        trail_activation_s = floor_to_step(trail_activation_raw, price_increment)
        callback_rate_pct = min(10.0, max(0.1, float(signal.exits.trail_callback_rate)))
        sl = float(sl_s)
        tp = float(tp_s)
        trail_activation = float(trail_activation_s)

        if debug_rounding_enabled():
            if (
                str(qty_raw) != qty_s
                or str(sl_raw) != sl_s
                or str(tp_raw) != tp_s
                or str(trail_activation_raw) != trail_activation_s
            ):
                print(
                    f"[executor][debug] exits rounding symbol={symbol} qty:{qty_raw}->{qty_s} "
                    f"sl:{sl_raw}->{sl_s} tp:{tp_raw}->{tp_s} trail:{trail_activation_raw}->{trail_activation_s}",
                    flush=True,
                )

        sl_id = f"phf-sl-{signal.signal_id[:18]}"
        tp_id = f"phf-tp-{signal.signal_id[:18]}"
        tr_id = f"phf-tr-{signal.signal_id[:18]}"

        plan = {
            "symbol": symbol,
            "qty": qty,
            "entry_fill_price": entry_px,
            "sl_trigger_price": sl,
            "tp_trigger_price": tp,
            "trail_activation_price": trail_activation,
            "trail_callback_rate": callback_rate_pct,
            "working_type": signal.exits.working_type,
            "sl_client_id": sl_id,
            "tp_client_id": tp_id,
            "tr_client_id": tr_id,
            "qty_rounded": qty_s,
            "sl_trigger_price_rounded": sl_s,
            "tp_trigger_price_rounded": tp_s,
            "trail_activation_price_rounded": trail_activation_s,
        }

        if self.cfg.dry_run:
            plan["status"] = "DRY_RUN"
            return plan

        async def _place_once() -> dict[str, Any]:
            out: dict[str, Any] = {}
            out["sl"] = await self.rest.place_algo_conditional(
                symbol=symbol,
                side=side_exit,
                order_type="STOP_MARKET",
                client_algo_id=sl_id,
                trigger_price=sl_s,
                quantity=qty_s,
                reduce_only=True,
                working_type=signal.exits.working_type,
            )
            if signal.exits.enable_tp:
                out["tp"] = await self.rest.place_algo_conditional(
                    symbol=symbol,
                    side=side_exit,
                    order_type="TAKE_PROFIT_MARKET",
                    client_algo_id=tp_id,
                    trigger_price=tp_s,
                    quantity=qty_s,
                    reduce_only=True,
                    working_type=signal.exits.working_type,
                )
            if signal.exits.enable_trailing:
                out["trailing"] = await self.rest.place_algo_conditional(
                    symbol=symbol,
                    side=side_exit,
                    order_type="TRAILING_STOP_MARKET",
                    client_algo_id=tr_id,
                    quantity=qty_s,
                    reduce_only=True,
                    activate_price=trail_activation_s,
                    callback_rate=callback_rate_pct,
                    working_type="MARK_PRICE",
                )
            return out

        try:
            orders = await _place_once()
            plan["orders"] = orders
            plan["status"] = "ATTACHED"
            return plan
        except Exception as exc:
            print(f"[executor] exit place failed signal_id={signal.signal_id} retry=1 err={exc}", flush=True)
            try:
                orders = await _place_once()
                plan["orders"] = orders
                plan["status"] = "ATTACHED_AFTER_RETRY"
                return plan
            except Exception as exc2:
                if "INVALID_TRIGGER_PRICE" in str(exc2):
                    print(
                        f"[executor] trailing params invalid signal_id={signal.signal_id} symbol={symbol} "
                        f"activatePrice={trail_activation_s} callbackRate={callback_rate_pct} "
                        f"hint=use activatePrice+callbackRate",
                        flush=True,
                    )
                plan["status"] = "EXIT_FAILED"
                plan["error"] = str(exc2)
                if self.cfg.safety_close_on_exit_fail:
                    try:
                        side = "SELL" if signal.direction == "LONG" else "BUY"
                        cid = f"phf-safety-{signal.signal_id[:16]}"
                        close_resp = await self.rest.new_order_market(symbol, side, qty_s, cid)
                        plan["safety_close"] = close_resp
                    except Exception as close_exc:
                        plan["safety_close_error"] = str(close_exc)
                return plan


class NautilusExecutorWorker:
    def __init__(self, cfg: ExecutorConfig) -> None:
        self.cfg = cfg
        self.queue = RedisQueue(
            redis_url=cfg.redis_url,
            queue_key=cfg.redis_queue_key,
            dlq_key=cfg.redis_dlq_key,
            processed_prefix=cfg.processed_prefix,
        )

        api_key, api_secret = resolve_live_credentials(cfg)
        self.http_client = httpx.AsyncClient(timeout=15.0)
        self.rest = BinanceFuturesREST(
            client=self.http_client,
            key=api_key,
            secret=api_secret,
            base=cfg.rest_base,
            timeout=15.0,
            working_type_default=cfg.working_type,
        )

        self.bridge = NautilusExecutionBridge(cfg, self.rest)

    def audit(self, record: dict[str, Any]) -> None:
        ensure_parent(self.cfg.trade_journal_path)
        row = dict(record)
        row.setdefault("ts_utc_ms", utc_ms())
        with open(self.cfg.trade_journal_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, separators=(",", ":")) + "\n")

    async def risk_gate(self, event: SignalEventV1) -> RiskGateResult:
        now = utc_ms()
        if self.cfg.kill_switch and not self.cfg.dry_run:
            return RiskGateResult(False, "kill_switch_enabled")

        cooldown_until = await self.queue.get_symbol_cooldown(event.symbol)
        if cooldown_until > now:
            return RiskGateResult(False, f"symbol_cooldown_until={cooldown_until}")

        open_positions = await self.bridge.count_open_positions()
        if open_positions >= self.cfg.max_open_positions:
            return RiskGateResult(False, f"open_positions={open_positions}")

        today = yyyymmdd_utc()
        trades_today = await self.queue.get_daily_trade_count(today)
        if trades_today >= self.cfg.max_trades_per_day:
            return RiskGateResult(False, f"max_trades_per_day_reached={trades_today}")

        return RiskGateResult(True, "ok")

    async def process_arm_entry(self, event: SignalEventV1) -> None:
        gate = await self.risk_gate(event)
        latency_ms = utc_ms() - event.ts_utc_ms

        if not gate.passed:
            print(f"[executor] ARM_ENTRY blocked signal_id={event.signal_id} reason={gate.reason}", flush=True)
            self.audit(
                {
                    "action": "arm_blocked",
                    "signal_id": event.signal_id,
                    "symbol": event.symbol,
                    "direction": event.direction,
                    "score": event.score,
                    "reason": gate.reason,
                    "latency_ms": latency_ms,
                }
            )
            return

        print(
            f"[executor] risk_gate pass signal_id={event.signal_id} symbol={event.symbol} reason={gate.reason}",
            flush=True,
        )

        base_position_amt = await self.bridge.symbol_position_amt(event.symbol)
        plan = await self.bridge.place_arm_entry(event)
        status = str(plan.get("status", "UNKNOWN"))

        if status == "VETO":
            reason = str(plan.get("reason", "veto"))
            if reason == "min_notional":
                print(
                    f"[executor] veto reason=min_notional signal_id={event.signal_id} symbol={event.symbol} "
                    f"qty={plan.get('qty_rounded')} last_price={plan.get('last_price')} "
                    f"notional={event.notional_usdt} required_min={plan.get('required_min_notional_usdt')}",
                    flush=True,
                )
            elif reason == "trigger_would_immediately_trigger":
                print(
                    f"[executor] veto reason=trigger_would_immediately_trigger signal_id={event.signal_id} "
                    f"symbol={event.symbol} direction={event.direction} "
                    f"trigger_raw={plan.get('trigger_price_raw')} trigger_q={plan.get('trigger_price_rounded')} "
                    f"ref={plan.get('trigger_reference_price')}",
                    flush=True,
                )
            self.audit(
                {
                    "action": "arm_veto",
                    "signal_id": event.signal_id,
                    "symbol": event.symbol,
                    "direction": event.direction,
                    "score": event.score,
                    "reason": reason,
                    "latency_ms": latency_ms,
                    "details": plan,
                }
            )
            return

        if status == "DRY_RUN":
            print(
                f"[executor] would place entry STOP_MARKET signal_id={event.signal_id} "
                f"symbol={event.symbol} trigger_price={plan.get('trigger_price_rounded')}",
                flush=True,
            )
            self.audit(
                {
                    "action": "arm_dry_run",
                    "signal_id": event.signal_id,
                    "symbol": event.symbol,
                    "direction": event.direction,
                    "score": event.score,
                    "latency_ms": latency_ms,
                    "details": plan,
                }
            )
            return

        print(
            f"[executor] ARM_ENTRY signal_id={event.signal_id} symbol={event.symbol} dir={event.direction} "
            f"score={event.score:.3f} plan={plan}",
            flush=True,
        )

        if status == "ARM_FAILED" or status == "ENTRY_FAILED":
            self.audit(
                {
                    "action": "arm_failed",
                    "signal_id": event.signal_id,
                    "symbol": event.symbol,
                    "direction": event.direction,
                    "score": event.score,
                    "latency_ms": latency_ms,
                    "details": plan,
                }
            )
            return

        if status == "FILLED":
            record = {
                "signal_id": event.signal_id,
                "symbol": event.symbol,
                "direction": event.direction,
                "entry_fill_price": plan.get("entry_fill_price"),
                "qty": plan.get("qty"),
                "size_increment": plan.get("size_increment"),
                "price_increment": plan.get("price_increment"),
                "engine": plan.get("engine"),
                "event": event.model_dump(mode="json"),
                "base_position_amt": base_position_amt,
                "created_at_utc_ms": utc_ms(),
            }
            exits = await self.bridge.attach_protective_exits(signal=event, record=record, position_amt=base_position_amt)
            self.audit(
                {
                    "action": "market_entry_and_exits",
                    "signal_id": event.signal_id,
                    "symbol": event.symbol,
                    "direction": event.direction,
                    "score": event.score,
                    "trigger_price": event.entry.trigger_price,
                    "entry_fill_price": plan.get("entry_fill_price"),
                    "engine": plan.get("engine"),
                    "latency_ms": latency_ms,
                    "details": {"entry": plan, "exits": exits},
                }
            )
            return

        if status != "ARMED":
            self.audit(
                {
                    "action": "arm_skipped",
                    "signal_id": event.signal_id,
                    "symbol": event.symbol,
                    "direction": event.direction,
                    "score": event.score,
                    "latency_ms": latency_ms,
                    "details": plan,
                }
            )
            return

        if not plan.get("entry_client_id") and not plan.get("algo_id"):
            self.audit(
                {
                    "action": "arm_failed",
                    "signal_id": event.signal_id,
                    "symbol": event.symbol,
                    "direction": event.direction,
                    "score": event.score,
                    "latency_ms": latency_ms,
                    "details": {"reason": "missing_ack_identifier", "plan": plan},
                }
            )
            return

        armed_record = {
            "signal_id": event.signal_id,
            "symbol": event.symbol,
            "direction": event.direction,
            "score": event.score,
            "trigger_price": event.entry.trigger_price,
            "entry_client_id": plan.get("entry_client_id"),
            "client_algo_id": plan.get("client_algo_id"),
            "algo_id": plan.get("algo_id"),
            "qty": plan.get("qty"),
            "size_increment": plan.get("size_increment"),
            "price_increment": plan.get("price_increment"),
            "engine": plan.get("engine"),
            "expires_at_utc_ms": event.entry.expires_at_utc_ms,
            "event": event.model_dump(mode="json"),
            "base_position_amt": base_position_amt,
            "created_at_utc_ms": utc_ms(),
        }
        await self.queue.save_armed(event.signal_id, armed_record, event.entry.expires_at_utc_ms)
        await self.queue.set_symbol_cooldown(event.symbol, utc_ms() + self.cfg.cooldown_sec * 1000)
        await self.queue.increment_daily_trade_count(yyyymmdd_utc())

        self.audit(
            {
                "action": "arm_created",
                "signal_id": event.signal_id,
                "symbol": event.symbol,
                "direction": event.direction,
                "score": event.score,
                "trigger_price": event.entry.trigger_price,
                "engine": plan.get("engine"),
                "latency_ms": latency_ms,
                "details": plan,
            }
        )

    async def process_cancel_arm(self, event: SignalEventV1) -> None:
        record = await self.queue.get_json(f"armed:{event.signal_id}")
        if not record:
            print(f"[executor] CANCEL_ARM missing armed record signal_id={event.signal_id}", flush=True)
            return
        cancel = await self.bridge.cancel_arm_entry(record)
        await self.queue.remove_armed(event.signal_id)
        self.audit({"action": "cancel_arm", "signal_id": event.signal_id, "symbol": event.symbol, "details": cancel})

    async def process_execute_market(self, event: SignalEventV1) -> None:
        gate = await self.risk_gate(event)
        if not gate.passed:
            print(f"[executor] EXECUTE_MARKET blocked signal_id={event.signal_id} reason={gate.reason}", flush=True)
            return

        # Force local confirm mode for explicit market fallback path.
        mutable = event.model_copy(deep=True)
        mutable.entry.mode = "LOCAL_CONFIRM_MARKET"
        plan = await self.bridge.place_arm_entry(mutable)
        print(f"[executor] EXECUTE_MARKET signal_id={event.signal_id} plan={plan}", flush=True)

        if str(plan.get("status")) != "FILLED":
            self.audit(
                {
                    "action": "execute_market_skipped",
                    "signal_id": event.signal_id,
                    "symbol": event.symbol,
                    "direction": event.direction,
                    "score": event.score,
                    "details": plan,
                }
            )
            return

        record = {
            "signal_id": event.signal_id,
            "symbol": event.symbol,
            "direction": event.direction,
            "entry_fill_price": plan.get("entry_fill_price"),
            "qty": plan.get("qty"),
            "size_increment": plan.get("size_increment"),
            "price_increment": plan.get("price_increment"),
            "engine": plan.get("engine"),
            "event": mutable.model_dump(mode="json"),
            "base_position_amt": await self.bridge.symbol_position_amt(event.symbol),
            "created_at_utc_ms": utc_ms(),
        }
        exits = await self.bridge.attach_protective_exits(signal=mutable, record=record, position_amt=record["base_position_amt"])
        self.audit(
            {
                "action": "execute_market",
                "signal_id": event.signal_id,
                "symbol": event.symbol,
                "direction": event.direction,
                "score": event.score,
                "details": {"entry": plan, "exits": exits},
            }
        )

    async def process_event(self, event: SignalEventV1) -> None:
        if event.event_type == "ARM_ENTRY":
            await self.process_arm_entry(event)
        elif event.event_type == "CANCEL_ARM":
            await self.process_cancel_arm(event)
        elif event.event_type == "EXECUTE_MARKET":
            await self.process_execute_market(event)
        else:
            raise RuntimeError(f"unsupported event_type={event.event_type}")

    async def consume_loop(self) -> None:
        while True:
            payload = await self.queue.consume(self.cfg.brpop_timeout_sec)
            if payload is None:
                continue

            event: Optional[SignalEventV1] = None
            try:
                event = SignalEventV1.from_json(payload)
            except Exception as exc:
                dlq_entry = {
                    "ts_utc_ms": utc_ms(),
                    "reason": f"parse_error:{exc}",
                    "payload": payload,
                }
                await self.queue.client.rpush(self.cfg.redis_dlq_key, json.dumps(dlq_entry, separators=(",", ":")))
                print(f"[executor] dropped invalid event payload err={exc}", flush=True)
                continue

            inserted = await self.queue.mark_processed_once(event.signal_id, self.cfg.idempotency_ttl_sec)
            if not inserted:
                print(f"[executor] already processed signal_id={event.signal_id}", flush=True)
                continue

            print(f"[executor] idempotency ok signal_id={event.signal_id}", flush=True)

            try:
                print(
                    f"[executor] event signal_id={event.signal_id} type={event.event_type} "
                    f"latency_ms={utc_ms() - event.ts_utc_ms}",
                    flush=True,
                )
                await self.process_event(event)
            except Exception as exc:
                await self.queue.clear_processed(event.signal_id)
                requeued, attempts = await self.queue.handle_failure(
                    signal_id=event.signal_id,
                    payload=payload,
                    reason=str(exc),
                    max_retries=self.cfg.max_retries,
                )
                action = "requeued" if requeued else "dead_lettered"
                print(
                    f"[executor] process error signal_id={event.signal_id} attempts={attempts} action={action} err={exc}",
                    flush=True,
                )
                await asyncio.sleep(self.cfg.retry_backoff_sec)

    async def expiry_cancel_loop(self) -> None:
        while True:
            try:
                due_ids = await self.queue.due_armed(utc_ms(), limit=100)
                for signal_id in due_ids:
                    record = await self.queue.get_json(f"armed:{signal_id}")
                    if not record:
                        await self.queue.remove_armed(signal_id)
                        continue

                    client_id = str(record.get("client_algo_id", "")).strip() or str(record.get("entry_client_id", "")).strip()
                    algo_id = str(record.get("algo_id", "")).strip()
                    if not client_id and not algo_id:
                        print(
                            f"[executor] arm expired skip signal_id={signal_id} reason=missing_cancel_identifier",
                            flush=True,
                        )
                        await self.queue.remove_armed(signal_id)
                        self.audit(
                            {
                                "action": "arm_expired_skip",
                                "signal_id": signal_id,
                                "symbol": record.get("symbol"),
                                "direction": record.get("direction"),
                                "details": {"reason": "missing_cancel_identifier"},
                            }
                        )
                        continue

                    cancel = await self.bridge.cancel_arm_entry(record)
                    await self.queue.remove_armed(signal_id)
                    print(f"[executor] arm expired signal_id={signal_id} cancel={cancel}", flush=True)
                    self.audit(
                        {
                            "action": "arm_expired_cancel",
                            "signal_id": signal_id,
                            "symbol": record.get("symbol"),
                            "direction": record.get("direction"),
                            "details": cancel,
                        }
                    )
            except Exception as exc:
                print(f"[executor] expiry loop error: {exc}", flush=True)
            await asyncio.sleep(max(2, self.cfg.arm_scan_interval_sec))

    async def fill_monitor_loop(self) -> None:
        while True:
            try:
                signal_ids = await self.queue.all_armed(limit=500)
                for signal_id in signal_ids:
                    record = await self.queue.get_json(f"armed:{signal_id}")
                    if not record:
                        await self.queue.remove_armed(signal_id)
                        continue

                    expires = int(record.get("expires_at_utc_ms", 0) or 0)
                    if expires > 0 and expires <= utc_ms():
                        continue

                    symbol = str(record.get("symbol", "")).upper()
                    direction = str(record.get("direction", "LONG")).upper()
                    base_amt = float(record.get("base_position_amt", 0.0) or 0.0)
                    pos_amt = await self.bridge.symbol_position_amt(symbol)

                    filled = False
                    if direction == "LONG" and pos_amt > base_amt + 1e-12:
                        filled = True
                    if direction == "SHORT" and pos_amt < base_amt - 1e-12:
                        filled = True
                    if not filled:
                        continue

                    event_data = record.get("event")
                    if not isinstance(event_data, dict):
                        print(f"[executor] armed record missing event signal_id={signal_id}", flush=True)
                        continue

                    event = SignalEventV1.model_validate(event_data)
                    exits = await self.bridge.attach_protective_exits(signal=event, record=record, position_amt=pos_amt)

                    await self.queue.remove_armed(signal_id)
                    print(
                        f"[executor] fill detected signal_id={signal_id} symbol={symbol} pos_amt={pos_amt} exits={exits.get('status')}",
                        flush=True,
                    )
                    self.audit(
                        {
                            "action": "entry_fill_attach_exits",
                            "signal_id": signal_id,
                            "symbol": symbol,
                            "direction": direction,
                            "entry_fill_price": record.get("entry_fill_price"),
                            "score": record.get("score"),
                            "details": exits,
                        }
                    )
            except Exception as exc:
                print(f"[executor] fill monitor error: {exc}", flush=True)

            await asyncio.sleep(max(2, self.cfg.arm_scan_interval_sec))

    async def run(self) -> None:
        await self.queue.connect_with_retry()
        await self.rest.ping_time_sync()
        await self.bridge.initialize()

        print(
            f"[executor] start engine={self.cfg.exec_engine} dry={self.cfg.dry_run} testnet={self.cfg.futures_testnet} "
            f"kill_switch={self.cfg.kill_switch} queue={self.cfg.redis_queue_key}",
            flush=True,
        )
        print(
            f"[executor] arm_settings min_entry_notional_usdt={self.cfg.min_entry_notional_usdt:.3f} "
            f"trigger_gap_ticks={self.cfg.trigger_gap_ticks} working_type={self.cfg.working_type}",
            flush=True,
        )

        await asyncio.gather(
            self.consume_loop(),
            self.expiry_cancel_loop(),
            self.fill_monitor_loop(),
        )

    async def close(self) -> None:
        await self.queue.close()
        await self.http_client.aclose()


async def main() -> None:
    from oms.nautilus_runtime_patch import apply_runtime_patches

    apply_runtime_patches()
    cfg = load_executor_config()
    worker = NautilusExecutorWorker(cfg)
    try:
        await worker.run()
    finally:
        await worker.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("bye", flush=True)
