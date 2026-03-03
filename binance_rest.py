#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import hmac
import math
import time
import urllib.parse
from dataclasses import dataclass
from decimal import Decimal
from decimal import InvalidOperation
from decimal import ROUND_DOWN
from typing import Any
from typing import Optional

import httpx


def ts_ms() -> int:
    return int(time.time() * 1000)


@dataclass
class TimeSync:
    offset_ms: int = 0


@dataclass
class SymbolFilters:
    qty_step: float
    qty_min: float
    price_tick: float


def sign_query(secret: str, query: str) -> str:
    return hmac.new(secret.encode("utf-8"), query.encode("utf-8"), hashlib.sha256).hexdigest()


def build_signed_params(params: dict[str, Any], secret: str, time_sync: TimeSync) -> dict[str, Any]:
    p = dict(params)
    p["timestamp"] = ts_ms() + time_sync.offset_ms
    p.setdefault("recvWindow", 5000)
    query = urllib.parse.urlencode(p, doseq=True)
    p["signature"] = sign_query(secret, query)
    return p


def _flt(d: dict[str, Any], key: str, default: str = "0") -> float:
    try:
        return float(d.get(key, default))
    except Exception:
        return float(default)


def _to_decimal(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0")


def _decimal_to_str(value: Decimal) -> str:
    s = format(value, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


def number_to_str(value: Any) -> str:
    return _decimal_to_str(_to_decimal(value))


def step_decimals(step: Any) -> int:
    s = _to_decimal(step)
    if s <= 0:
        return 0
    n = s.normalize()
    exp = n.as_tuple().exponent
    return max(0, -exp)


def floor_to_step(value: Any, step: Any) -> str:
    v = _to_decimal(value)
    s = _to_decimal(step)
    if s <= 0:
        return _decimal_to_str(v)
    units = (v / s).to_integral_value(rounding=ROUND_DOWN)
    floored = units * s
    decimals = step_decimals(s)
    quant = Decimal(1).scaleb(-decimals)
    return _decimal_to_str(floored.quantize(quant))


def parse_symbol_filters(sym_info: dict[str, Any]) -> SymbolFilters:
    filters = {f.get("filterType"): f for f in sym_info.get("filters", []) if isinstance(f, dict)}
    lot = filters.get("LOT_SIZE") or filters.get("MARKET_LOT_SIZE") or {}
    qty_step = _flt(lot, "stepSize", "0.001")
    qty_min = _flt(lot, "minQty", "0.0")
    pf = filters.get("PRICE_FILTER") or {}
    price_tick = _flt(pf, "tickSize", "0.0001")
    return SymbolFilters(qty_step=qty_step, qty_min=qty_min, price_tick=price_tick)


def round_step(x: float, step: float) -> float:
    if step <= 0:
        return x
    return math.floor(x / step) * step


def round_tick(x: float, tick: float) -> float:
    if tick <= 0:
        return x
    return math.floor(x / tick) * tick


class BinanceFuturesREST:
    def __init__(
        self,
        *,
        client: httpx.AsyncClient,
        key: str,
        secret: str,
        base: str,
        timeout: float = 15.0,
        working_type_default: str = "MARK_PRICE",
    ):
        self.client = client
        self.key = key
        self.secret = secret
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.time_sync = TimeSync()
        self.working_type_default = working_type_default

    async def _public_get(self, path: str, params: Optional[dict[str, Any]] = None) -> Any:
        r = await self.client.get(self.base + path, params=params, timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    async def _signed(self, method: str, path: str, params: Optional[dict[str, Any]] = None) -> Any:
        if not self.key or not self.secret:
            raise RuntimeError("Missing BINANCE_API_KEY/SECRET")

        signed = build_signed_params(params or {}, self.secret, self.time_sync)
        headers = {"X-MBX-APIKEY": self.key}
        method = method.upper()

        if method == "GET":
            r = await self.client.get(self.base + path, params=signed, headers=headers, timeout=self.timeout)
        elif method == "POST":
            r = await self.client.post(self.base + path, params=signed, headers=headers, timeout=self.timeout)
        elif method == "DELETE":
            r = await self.client.delete(self.base + path, params=signed, headers=headers, timeout=self.timeout)
        elif method == "PUT":
            r = await self.client.put(self.base + path, params=signed, headers=headers, timeout=self.timeout)
        else:
            raise ValueError(f"Unsupported method {method}")

        if r.status_code >= 400:
            try:
                return {"ok": False, "status": r.status_code, "error": r.json()}
            except Exception:
                return {"ok": False, "status": r.status_code, "error": r.text}
        return r.json()

    async def ping_time_sync(self) -> None:
        data = await self._public_get("/fapi/v1/time")
        server = int(data.get("serverTime", ts_ms()))
        self.time_sync.offset_ms = server - ts_ms()

    async def exchange_info(self) -> Any:
        return await self._public_get("/fapi/v1/exchangeInfo")

    async def ticker_24h(self) -> Any:
        return await self._public_get("/fapi/v1/ticker/24hr")

    async def ticker_price(self, symbol: str) -> float:
        data = await self._public_get("/fapi/v2/ticker/price", {"symbol": symbol})
        return float(data.get("price", 0.0) or 0.0)

    async def ticker_book(self, symbol: str) -> Any:
        return await self._public_get("/fapi/v1/ticker/bookTicker", {"symbol": symbol})

    async def klines(
        self,
        symbol: str,
        interval: str,
        limit: int,
        start_time: int | None = None,
        end_time: int | None = None,
    ) -> Any:
        params: dict[str, Any] = {"symbol": symbol, "interval": interval, "limit": limit}
        if start_time is not None:
            params["startTime"] = int(start_time)
        if end_time is not None:
            params["endTime"] = int(end_time)
        return await self._public_get("/fapi/v1/klines", params)

    async def premium_index_all(self) -> Any:
        return await self._public_get("/fapi/v1/premiumIndex")

    async def premium_index(self, symbol: str) -> Any:
        return await self._public_get("/fapi/v1/premiumIndex", {"symbol": symbol})

    async def open_interest(self, symbol: str) -> Any:
        return await self._public_get("/fapi/v1/openInterest", {"symbol": symbol})

    async def set_leverage(self, symbol: str, leverage: int) -> Any:
        return await self._signed("POST", "/fapi/v1/leverage", {"symbol": symbol, "leverage": leverage})

    async def set_margin_type(self, symbol: str, isolated: bool) -> Any:
        mt = "ISOLATED" if isolated else "CROSSED"
        return await self._signed("POST", "/fapi/v1/marginType", {"symbol": symbol, "marginType": mt})

    async def new_order_market(self, symbol: str, side: str, quantity: Any, new_client_order_id: str) -> Any:
        params = {
            "symbol": symbol,
            "side": side,
            "type": "MARKET",
            "quantity": number_to_str(quantity),
            "newClientOrderId": new_client_order_id,
            "newOrderRespType": "RESULT",
        }
        return await self._signed("POST", "/fapi/v1/order", params)

    async def new_order_stop_market(
        self,
        *,
        symbol: str,
        side: str,
        stop_price: Any,
        quantity: Any,
        new_client_order_id: str,
        reduce_only: bool = False,
        working_type: Optional[str] = None,
    ) -> Any:
        params: dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "type": "STOP_MARKET",
            "stopPrice": number_to_str(stop_price),
            "quantity": number_to_str(quantity),
            "workingType": working_type or self.working_type_default,
            "newClientOrderId": new_client_order_id,
            "newOrderRespType": "RESULT",
        }
        if reduce_only:
            params["reduceOnly"] = "true"
        return await self._signed("POST", "/fapi/v1/order", params)

    async def cancel_order(
        self,
        *,
        symbol: str,
        orig_client_order_id: Optional[str] = None,
        order_id: Optional[int] = None,
    ) -> Any:
        params: dict[str, Any] = {"symbol": symbol}
        if orig_client_order_id:
            params["origClientOrderId"] = orig_client_order_id
        if order_id is not None:
            params["orderId"] = order_id
        return await self._signed("DELETE", "/fapi/v1/order", params)

    async def query_order(
        self,
        *,
        symbol: str,
        orig_client_order_id: Optional[str] = None,
        order_id: Optional[int] = None,
    ) -> Any:
        params: dict[str, Any] = {"symbol": symbol}
        if orig_client_order_id:
            params["origClientOrderId"] = orig_client_order_id
        if order_id is not None:
            params["orderId"] = order_id
        return await self._signed("GET", "/fapi/v1/order", params)

    async def place_algo_conditional(
        self,
        *,
        symbol: str,
        side: str,
        order_type: str,
        client_algo_id: str,
        trigger_price: Optional[Any] = None,
        quantity: Optional[Any] = None,
        reduce_only: bool = True,
        activate_price: Optional[Any] = None,
        callback_rate: Optional[Any] = None,
        working_type: Optional[str] = None,
    ) -> Any:
        params: dict[str, Any] = {
            "algoType": "CONDITIONAL",
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "workingType": working_type or self.working_type_default,
            "clientAlgoId": client_algo_id,
            "newOrderRespType": "RESULT",
        }
        if reduce_only:
            params["reduceOnly"] = "true"
        if trigger_price is not None:
            params["triggerPrice"] = number_to_str(trigger_price)
        if quantity is not None:
            params["quantity"] = number_to_str(quantity)
        if activate_price is not None:
            params["activatePrice"] = number_to_str(activate_price)
        if callback_rate is not None:
            params["callbackRate"] = number_to_str(callback_rate)

        return await self._signed("POST", "/fapi/v1/algoOrder", params)

    async def query_algo_order(
        self,
        *,
        algo_id: Optional[int] = None,
        client_algo_id: Optional[str] = None,
    ) -> Any:
        params: dict[str, Any] = {}
        if algo_id is not None:
            params["algoId"] = algo_id
        if client_algo_id:
            params["clientAlgoId"] = client_algo_id
        return await self._signed("GET", "/fapi/v1/algoOrder", params)

    async def cancel_algo_order(
        self,
        *,
        algo_id: Optional[int] = None,
        client_algo_id: Optional[str] = None,
    ) -> Any:
        params: dict[str, Any] = {}
        if algo_id is not None:
            params["algoId"] = algo_id
        if client_algo_id:
            params["clientAlgoId"] = client_algo_id
        return await self._signed("DELETE", "/fapi/v1/algoOrder", params)

    async def open_algo_orders(self, symbol: Optional[str] = None) -> Any:
        params: dict[str, Any] = {}
        if symbol:
            params["symbol"] = symbol
        return await self._signed("GET", "/fapi/v1/openAlgoOrders", params)

    async def cancel_all_algo_orders(self, symbol: str) -> Any:
        return await self._signed("DELETE", "/fapi/v1/algoOpenOrders", {"symbol": symbol})

    async def position_risk(self) -> Any:
        return await self._signed("GET", "/fapi/v2/positionRisk", {})

    async def open_orders(self, symbol: Optional[str] = None) -> Any:
        params: dict[str, Any] = {}
        if symbol:
            params["symbol"] = symbol
        return await self._signed("GET", "/fapi/v1/openOrders", params)

    async def cancel_all_orders(self, symbol: str) -> Any:
        return await self._signed("DELETE", "/fapi/v1/allOpenOrders", {"symbol": symbol})

    async def open_effective_orders(self, symbol: Optional[str] = None) -> dict[str, Any]:
        standard = await self.open_orders(symbol)
        algo = await self.open_algo_orders(symbol)
        return {"standard": standard, "algo": algo}

    async def cancel_all_effective_orders(self, symbol: str) -> dict[str, Any]:
        standard = await self.cancel_all_orders(symbol)
        algo = await self.cancel_all_algo_orders(symbol)
        return {"standard": standard, "algo": algo}

    async def listen_key_new(self) -> Any:
        return await self._signed("POST", "/fapi/v1/listenKey", {})

    async def listen_key_keepalive(self, listen_key: str) -> Any:
        return await self._signed("PUT", "/fapi/v1/listenKey", {"listenKey": listen_key})
