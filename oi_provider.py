#!/usr/bin/env python3
from __future__ import annotations

import time
from dataclasses import dataclass
from dataclasses import replace
from typing import Any
from typing import Optional

from binance_rest import BinanceFuturesREST


def utc_ms() -> int:
    return int(time.time() * 1000)


def _safe_float(value: Any) -> Optional[float]:
    try:
        out = float(value)
    except Exception:
        return None
    if out != out:
        return None
    return out


@dataclass
class OIQuote:
    symbol: str
    oi_base: Optional[float]
    mark_price: Optional[float]
    oi_usdt: Optional[float]
    oi_ts_utc_ms: int
    fetched_ts_utc_ms: int
    oi_source: str
    oi_error: str | None = None
    is_cached: bool = False

    def age_seconds(self, now_ts_ms: int | None = None) -> float:
        now = now_ts_ms if now_ts_ms is not None else utc_ms()
        return max(0.0, (now - int(self.oi_ts_utc_ms)) / 1000.0)


class OpenInterestProvider:
    """Cached Binance Futures OI notional provider for arm-stage gating."""

    def __init__(self, *, rest: BinanceFuturesREST, ttl_sec: int = 45) -> None:
        self.rest = rest
        self.ttl_sec = max(5, int(ttl_sec))
        self._cache: dict[str, OIQuote] = {}

    async def get(self, symbol: str) -> OIQuote:
        symbol = str(symbol or "").upper().strip()
        now = utc_ms()
        cached = self._cache.get(symbol)
        if cached is not None:
            age_ms = now - int(cached.fetched_ts_utc_ms)
            if age_ms <= self.ttl_sec * 1000:
                return replace(cached, is_cached=True)

        try:
            oi_payload = await self.rest.open_interest(symbol)
            mark_payload = await self.rest.premium_index(symbol)

            oi_base = _safe_float((oi_payload or {}).get("openInterest"))
            mark_price = _safe_float((mark_payload or {}).get("markPrice"))
            oi_ts = int((oi_payload or {}).get("time") or now)
            if oi_ts <= 0:
                oi_ts = now

            oi_usdt: float | None = None
            if oi_base is not None and mark_price is not None and mark_price > 0:
                oi_usdt = oi_base * mark_price

            if oi_base is None:
                quote = OIQuote(
                    symbol=symbol,
                    oi_base=None,
                    mark_price=mark_price,
                    oi_usdt=None,
                    oi_ts_utc_ms=oi_ts,
                    fetched_ts_utc_ms=now,
                    oi_source="/fapi/v1/openInterest+/fapi/v1/premiumIndex",
                    oi_error="open_interest_missing",
                )
            else:
                quote = OIQuote(
                    symbol=symbol,
                    oi_base=oi_base,
                    mark_price=mark_price,
                    oi_usdt=oi_usdt,
                    oi_ts_utc_ms=oi_ts,
                    fetched_ts_utc_ms=now,
                    oi_source="/fapi/v1/openInterest+/fapi/v1/premiumIndex",
                    oi_error=None,
                )
        except Exception as exc:
            quote = OIQuote(
                symbol=symbol,
                oi_base=None,
                mark_price=None,
                oi_usdt=None,
                oi_ts_utc_ms=now,
                fetched_ts_utc_ms=now,
                oi_source="/fapi/v1/openInterest",
                oi_error=str(exc),
            )

        self._cache[symbol] = quote
        return quote
