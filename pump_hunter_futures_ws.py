#!/usr/bin/env python3
"""
Pump Hunter Futures Producer (v2)
=================================

Default behavior:
- Detect pre-pump setups from websocket candle closes.
- Run quality/veto gates.
- Publish ARM_WATCH candidates for AI gatekeeper, then ARM_ENTRY from gatekeeper.
- In shadow mode (`AI_ENFORCE=0`), producer also publishes ARM_ENTRY directly.

Fallback behavior:
- Legacy direct Binance REST execution path is preserved and can be enabled with:
  EXECUTION_BACKEND=legacy_rest or SIGNAL_MODE=legacy_execute
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import random
import time
from collections import Counter
from collections import deque
from dataclasses import dataclass
from dataclasses import field
from typing import Any
from typing import Optional

import httpx
import websockets

from ai_store import PumpAIStore
from binance_rest import BinanceFuturesREST
from binance_rest import SymbolFilters
from binance_rest import floor_to_step
from binance_rest import parse_symbol_filters
from binance_rest import round_step
from binance_rest import round_tick
from config import ProducerConfig
from config import load_producer_config
from quality import calc_entry_distance_pct
from quality import calc_recent_pump_pct
from quality import calc_trigger_price_directional
from quality import collect_veto_reasons
from quality import score_signal
from quality import spread_bps_from_book
from redis_queue import RedisQueue
from signal_event import build_arm_entry_event
from signal_event import build_arm_watch_event


# -----------------------------
# State / time
# -----------------------------
def ts_ms() -> int:
    return int(time.time() * 1000)


def now_s() -> int:
    return int(time.time())


def _safe_float(value: Any, default: float | None = None) -> float | None:
    try:
        parsed = float(value)
    except Exception:
        return default
    if math.isnan(parsed) or math.isinf(parsed):
        return default
    return parsed


def load_state(state_path: str) -> dict[str, Any]:
    if not os.path.exists(state_path):
        return {"open": {}, "cooldown": {}, "last_universe": [], "oi": {}, "funding": {}}
    try:
        with open(state_path, "r", encoding="utf-8") as f:
            st = json.load(f)
            for key in ("open", "cooldown", "last_universe", "oi", "funding"):
                st.setdefault(key, {} if key in ("open", "cooldown", "oi", "funding") else [])
            return st
    except Exception:
        return {"open": {}, "cooldown": {}, "last_universe": [], "oi": {}, "funding": {}}


def save_state(state_path: str, state: dict[str, Any]) -> None:
    tmp = state_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)
    os.replace(tmp, state_path)


# -----------------------------
# Candle storage
# -----------------------------
@dataclass
class Candle:
    open_time: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    close_time: int


class Ring:
    def __init__(self, maxlen: int):
        self.d = deque(maxlen=maxlen)

    def extend(self, candles: list[Candle]) -> None:
        for c in candles:
            self.d.append(c)

    def append(self, c: Candle) -> None:
        self.d.append(c)

    def __len__(self) -> int:
        return len(self.d)

    def as_lists(self) -> tuple[list[float], list[float], list[float], list[float], list[float]]:
        close = [c.close for c in self.d]
        high = [c.high for c in self.d]
        low = [c.low for c in self.d]
        vol = [c.volume for c in self.d]
        open_ = [c.open for c in self.d]
        return open_, high, low, close, vol


# -----------------------------
# OI ring per symbol
# -----------------------------
@dataclass
class OISample:
    t_ms: int
    oi: float


class OIRing:
    def __init__(self, maxlen: int = 128):
        self.d = deque(maxlen=maxlen)

    def add(self, t_ms: int, oi: float) -> None:
        self.d.append(OISample(t_ms, oi))

    def change_pct(self, window_minutes: int) -> Optional[float]:
        if len(self.d) < 2:
            return None
        target_age_ms = max(60_000, window_minutes * 60 * 1000)
        newest = self.d[-1]
        older = None
        for sample in reversed(self.d):
            if newest.t_ms - sample.t_ms >= target_age_ms:
                older = sample
                break
        if older is None or older.oi <= 0:
            return None
        return (newest.oi / older.oi - 1.0) * 100.0


@dataclass
class FundingResult:
    ok: bool
    rate: Optional[float]
    reason: str


@dataclass
class OIResult:
    ok: bool
    reason: str
    oi_base: Optional[float]
    mark_price: Optional[float]
    oi_notional_usdt: Optional[float]
    oi_change_pct: Optional[float]
    source: str = "openInterest"


@dataclass
class ProducerCycleStats:
    universe_selected: int = 0
    scanned_count: int = 0
    candidates_built: int = 0
    watch_published: int = 0
    signal_published: int = 0
    blocked_reasons: Counter[str] = field(default_factory=Counter)

    def set_universe(self, count: int) -> None:
        self.universe_selected = max(0, int(count))

    def mark_scanned(self) -> None:
        self.scanned_count += 1

    def mark_candidate_built(self) -> None:
        self.candidates_built += 1

    def mark_watch_published(self) -> None:
        self.watch_published += 1

    def mark_signal_published(self) -> None:
        self.signal_published += 1

    def mark_blocked(self, reason: str) -> None:
        key = (reason or "unknown").strip() or "unknown"
        self.blocked_reasons[key] += 1

    def snapshot_and_reset(self) -> dict[str, Any]:
        top = self.blocked_reasons.most_common(8)
        payload = {
            "universe_selected": self.universe_selected,
            "scanned_count": self.scanned_count,
            "candidates_built": self.candidates_built,
            "watch_published": self.watch_published,
            "signal_published": self.signal_published,
            "dropped_by_reason": dict(self.blocked_reasons),
            "blocked_top": top,
        }
        self.scanned_count = 0
        self.candidates_built = 0
        self.watch_published = 0
        self.signal_published = 0
        self.blocked_reasons.clear()
        return payload


# -----------------------------
# Indicators
# -----------------------------
def ema_last(values: list[float], period: int) -> Optional[float]:
    if len(values) < period:
        return None
    alpha = 2.0 / (period + 1.0)
    e = values[0]
    for v in values[1:]:
        e = alpha * v + (1 - alpha) * e
    return e


def sma_last(values: list[float], period: int) -> Optional[float]:
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def std_last(values: list[float], period: int) -> Optional[float]:
    if len(values) < period:
        return None
    m = sum(values[-period:]) / period
    var = sum((x - m) ** 2 for x in values[-period:]) / period
    return math.sqrt(var)


def rsi_last(close: list[float], period: int = 14) -> Optional[float]:
    if len(close) < period + 1:
        return None
    gains: list[float] = []
    losses: list[float] = []
    for i in range(1, period + 1):
        d = close[i] - close[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    for i in range(period + 1, len(close)):
        d = close[i] - close[i - 1]
        gain = max(d, 0.0)
        loss = max(-d, 0.0)
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
    rs = avg_gain / (avg_loss + 1e-12)
    return 100.0 - (100.0 / (1.0 + rs))


def macd_hist_last(close: list[float], fast: int = 12, slow: int = 26, signal: int = 9) -> Optional[float]:
    if len(close) < slow + signal + 2:
        return None

    def ema_series(vals: list[float], p: int) -> list[float]:
        alpha = 2.0 / (p + 1.0)
        out: list[float] = []
        e = vals[0]
        out.append(e)
        for v in vals[1:]:
            e = alpha * v + (1 - alpha) * e
            out.append(e)
        return out

    e_fast = ema_series(close, fast)
    e_slow = ema_series(close, slow)
    macd_line = [a - b for a, b in zip(e_fast, e_slow)]
    sig = ema_series(macd_line, signal)
    return macd_line[-1] - sig[-1]


def bollinger_pctb_last(close: list[float], period: int = 20, stdev: float = 2.0) -> Optional[float]:
    m = sma_last(close, period)
    s = std_last(close, period)
    if m is None or s is None:
        return None
    upper = m + stdev * s
    lower = m - stdev * s
    return (close[-1] - lower) / (upper - lower + 1e-12)


def volume_ratio_last(vol: list[float], period: int = 20) -> Optional[float]:
    m = sma_last(vol, period)
    if m is None:
        return None
    return vol[-1] / (m + 1e-12)


def price_position_last(close: list[float], high: list[float], low: list[float], lookback: int = 50) -> Optional[float]:
    if len(close) < lookback:
        return None
    hh = max(high[-lookback:])
    ll = min(low[-lookback:])
    return (close[-1] - ll) / (hh - ll + 1e-12)


def compute_features(ring: Ring) -> Optional[dict[str, float]]:
    if len(ring) < 60:
        return None
    open_, high, low, close, vol = ring.as_lists()
    rsi14 = rsi_last(close, 14)
    rsi_prev = rsi_last(close[:-1], 14)
    ema9 = ema_last(close, 9)
    ema21 = ema_last(close, 21)
    macd_hist = macd_hist_last(close)
    bb_pct_b = bollinger_pctb_last(close, 20, 2.0)
    vr = volume_ratio_last(vol, 20)
    pos = price_position_last(close, high, low, 50)
    ret1 = (close[-1] / close[-2] - 1.0) * 100.0
    ret3 = (close[-1] / close[-4] - 1.0) * 100.0
    ret5 = (close[-1] / close[-6] - 1.0) * 100.0
    rsi_slope = 0.0 if rsi_prev is None else float(rsi14 - rsi_prev)
    candle_high = high[-1]
    candle_low = low[-1]
    candle_open = open_[-1]
    candle_close = close[-1]
    candle_range = max(candle_high - candle_low, 1e-12)
    upper_wick = max(0.0, candle_high - max(candle_open, candle_close))
    upper_wick_ratio = upper_wick / candle_range
    close_pos = (candle_close - candle_low) / candle_range
    if None in (rsi14, ema9, ema21, macd_hist, bb_pct_b, vr, pos):
        return None
    return {
        "close": float(close[-1]),
        "ret_1_pct": float(ret1),
        "ret_3_pct": float(ret3),
        "ret_5_pct": float(ret5),
        "rsi_14": float(rsi14),
        "rsi_slope": float(rsi_slope),
        "ema_9": float(ema9),
        "ema_21": float(ema21),
        "macd_histogram": float(macd_hist),
        "bb_pct_b": float(bb_pct_b),
        "volume_ratio": float(vr),
        "price_position": float(pos),
        "upper_wick_ratio": float(upper_wick_ratio),
        "close_pos": float(close_pos),
    }


def evaluate_pre_pump_setup(feats: dict[str, float], cfg: ProducerConfig) -> tuple[bool, str]:
    if feats["volume_ratio"] < cfg.thr_vol_ratio_watch:
        return False, "vol_ratio_watch"
    if not (cfg.thr_rsi_min <= feats["rsi_14"] <= cfg.thr_rsi_max):
        return False, "rsi_range"
    if feats["macd_histogram"] <= 0:
        return False, "macd_hist_not_positive"
    if feats["ema_9"] <= feats["ema_21"]:
        return False, "ema_cross_not_bullish"
    if feats["price_position"] < cfg.thr_price_pos_min:
        return False, "price_position_low"
    if feats["bb_pct_b"] < cfg.thr_bb_pct_b_min:
        return False, "bb_pct_b_low"
    if feats["ret_1_pct"] > cfg.thr_ret1_max_pct:
        return False, "ret1_too_hot"
    return True, "ok"


def is_pre_pump_setup(feats: dict[str, float], cfg: ProducerConfig) -> bool:
    ok, _ = evaluate_pre_pump_setup(feats, cfg)
    return ok


def evaluate_pre_dump_setup(feats: dict[str, float], cfg: ProducerConfig) -> tuple[bool, str]:
    if feats["volume_ratio"] < cfg.thr_vol_ratio_watch:
        return False, "vol_ratio_watch"
    if not (100 - cfg.thr_rsi_max <= feats["rsi_14"] <= 100 - cfg.thr_rsi_min):
        return False, "rsi_range"
    if feats["macd_histogram"] >= 0:
        return False, "macd_hist_not_negative"
    if feats["ema_9"] >= feats["ema_21"]:
        return False, "ema_cross_not_bearish"
    if feats["price_position"] > (1.0 - cfg.thr_price_pos_min):
        return False, "price_position_high"
    if feats["bb_pct_b"] > (1.0 - cfg.thr_bb_pct_b_min):
        return False, "bb_pct_b_high"
    if feats["ret_1_pct"] < -cfg.thr_ret1_max_pct:
        return False, "ret1_too_dumped"
    return True, "ok"


def is_pre_dump_setup(feats: dict[str, float], cfg: ProducerConfig) -> bool:
    ok, _ = evaluate_pre_dump_setup(feats, cfg)
    return ok


def evaluate_pump_exhaustion_short_setup(
    feats: dict[str, float],
    pump_exh_pct: float,
    change24h_pct: float,
    cfg: ProducerConfig,
) -> tuple[bool, str]:
    if change24h_pct < cfg.exh_min_24h_change_pct:
        return False, "exh_24h_change_low"
    if pump_exh_pct < cfg.exh_pump_min_pct:
        return False, "exh_pump_pct_low"
    if pump_exh_pct > cfg.exh_pump_max_pct:
        return False, "exh_pump_pct_high"
    if feats["rsi_14"] < cfg.exh_rsi_min:
        return False, "exh_rsi_low"
    if feats["bb_pct_b"] < cfg.exh_bb_pct_b_min:
        return False, "exh_bb_pct_b_low"
    if feats["price_position"] < cfg.exh_price_pos_min:
        return False, "exh_price_pos_low"
    if feats.get("ret_5_pct", 0.0) < cfg.exh_ret_5m_min_pct:
        return False, "exh_ret5_low"
    reversal_ok = (
        feats.get("ret_1_pct", 0.0) <= cfg.exh_ret_1m_max_pct
        or (
            feats.get("upper_wick_ratio", 0.0) >= cfg.exh_upper_wick_ratio_min
            and feats.get("close_pos", 1.0) <= cfg.exh_close_pos_max
        )
    )
    if not reversal_ok:
        return False, "exh_reversal_not_confirmed"
    if cfg.exh_require_rsi_slope_neg and feats.get("rsi_slope", 0.0) > 0.0:
        return False, "exh_rsi_slope_positive"
    if feats["volume_ratio"] < cfg.thr_vol_ratio_watch:
        return False, "vol_ratio_watch"
    return True, "ok"


def is_entry_trigger(feats: dict[str, float], direction: str, cfg: ProducerConfig) -> bool:
    if direction == "LONG":
        return is_pre_pump_setup(feats, cfg) and feats["volume_ratio"] >= cfg.thr_vol_ratio_entry
    return is_pre_dump_setup(feats, cfg) and feats["volume_ratio"] >= cfg.thr_vol_ratio_entry


# -----------------------------
# Universe / warmup / WS context
# -----------------------------
@dataclass
class SymbolCtx:
    symbol: str
    filters: SymbolFilters
    ring: Ring
    oi_ring: OIRing
    quote_volume_24h: float
    price_change_pct_24h: float = 0.0
    last_oi_fetch_s: int = 0


@dataclass
class FundingCache:
    m: dict[str, float]
    last_refresh_s: int = 0


def kline_stream_name(symbol: str, interval: str) -> str:
    return f"{symbol.lower()}@kline_{interval}"


async def build_universe(rest: BinanceFuturesREST, cfg: ProducerConfig) -> list[dict[str, Any]]:
    tickers = await rest.ticker_24h()
    out_pre: list[dict[str, Any]] = []
    for t in tickers:
        try:
            sym = str(t.get("symbol", "")).upper()
            if not sym.endswith("USDT"):
                continue
            if sym in cfg.exclude_symbols:
                continue
            if any(x in sym for x in ("UPUSDT", "DOWNUSDT", "BULLUSDT", "BEARUSDT")):
                continue
            qv = float(t.get("quoteVolume", 0) or 0)
            if qv < cfg.min_quote_vol_24h:
                continue
            last = float(t.get("lastPrice", 0) or 0)
            if last <= 0:
                continue
            price_change_pct = float(t.get("priceChangePercent", 0) or 0)
            out_pre.append(
                {
                    "symbol": sym,
                    "quoteVolume": qv,
                    "lastPrice": last,
                    "priceChangePercent": price_change_pct,
                }
            )
        except Exception:
            continue

    tradable_perps: set[str] | None = None
    try:
        exch = await rest.exchange_info()
        symbols = exch.get("symbols", []) if isinstance(exch, dict) else []
        tradable_perps = set()
        for row in symbols:
            if not isinstance(row, dict):
                continue
            sym = str(row.get("symbol", "")).upper()
            quote = str(row.get("quoteAsset", "")).upper()
            contract_type = str(row.get("contractType", "")).upper()
            status = str(row.get("status", "")).upper()
            if not sym.endswith("USDT"):
                continue
            if quote != "USDT":
                continue
            if contract_type != "PERPETUAL":
                continue
            if status != "TRADING":
                continue
            tradable_perps.add(sym)
    except Exception as exc:
        print(
            f"[universe] WARN futures exchangeInfo filter unavailable err={exc}; "
            "using ticker-only universe fallback",
            flush=True,
        )

    if tradable_perps is not None:
        out = [row for row in out_pre if row["symbol"] in tradable_perps]
        dropped = len(out_pre) - len(out)
        dropped_examples = [row["symbol"] for row in out_pre if row["symbol"] not in tradable_perps][:8]
        print(
            f"[universe] futures_filter before={len(out_pre)} after={len(out)} dropped={dropped} "
            f"dropped_examples={dropped_examples}",
            flush=True,
        )
    else:
        out = out_pre

    if cfg.setup_mode == "pump_exhaustion_short":
        out.sort(
            key=lambda x: (float(x.get("priceChangePercent", 0.0)), float(x.get("quoteVolume", 0.0))),
            reverse=True,
        )
        print(
            "[universe] sort_mode=gainers_then_quote_volume setup_mode=pump_exhaustion_short",
            flush=True,
        )
    else:
        out.sort(key=lambda x: x["quoteVolume"], reverse=True)
        print(
            f"[universe] sort_mode=quote_volume setup_mode={cfg.setup_mode}",
            flush=True,
        )
    return out[: cfg.universe_top_n]


async def warmup_klines(rest: BinanceFuturesREST, cfg: ProducerConfig, symbol: str, ring: Ring) -> None:
    data = await rest.klines(symbol, cfg.interval, cfg.klines_limit)
    candles: list[Candle] = []
    for k in data:
        candles.append(
            Candle(
                open_time=int(k[0]),
                open=float(k[1]),
                high=float(k[2]),
                low=float(k[3]),
                close=float(k[4]),
                volume=float(k[5]),
                close_time=int(k[6]),
            )
        )
    ring.extend(candles)


async def funding_refresher(
    rest: BinanceFuturesREST,
    cfg: ProducerConfig,
    cache: FundingCache,
    stop_evt: asyncio.Event,
) -> None:
    if not cfg.enable_funding_filter:
        return
    while not stop_evt.is_set():
        try:
            arr = await rest.premium_index_all()
            if isinstance(arr, dict):
                arr = [arr]
            new_map: dict[str, float] = {}
            for it in arr:
                try:
                    sym = str(it.get("symbol", "")).upper()
                    fr = float(it.get("lastFundingRate", 0) or 0)
                    new_map[sym] = fr
                except Exception:
                    continue
            cache.m = new_map
            cache.last_refresh_s = now_s()
        except Exception as exc:
            print(f"[funding] refresh error: {exc}", flush=True)
        await asyncio.sleep(max(5, cfg.funding_refresh_sec))


def funding_result(symbol: str, direction: str, cfg: ProducerConfig, cache: FundingCache) -> FundingResult:
    if not cfg.enable_funding_filter:
        return FundingResult(ok=True, rate=None, reason="funding_filter_disabled")
    fr = cache.m.get(symbol)
    if fr is None:
        return FundingResult(ok=False, rate=None, reason="funding_missing")
    if abs(fr) > cfg.funding_abs_max:
        return FundingResult(ok=False, rate=fr, reason=f"funding_abs_too_high|{fr}")
    if direction == "LONG" and fr > cfg.funding_max_long:
        return FundingResult(ok=False, rate=fr, reason=f"funding_too_positive_for_long|{fr}")
    if direction == "SHORT" and fr < cfg.funding_min_short:
        return FundingResult(ok=False, rate=fr, reason=f"funding_too_negative_for_short|{fr}")
    return FundingResult(ok=True, rate=fr, reason="funding_ok")


def _enforce_at_watch(cfg: ProducerConfig) -> bool:
    return cfg.oi_enforce_stage == "watch"


def _enforce_at_arm(cfg: ProducerConfig) -> bool:
    return cfg.oi_enforce_stage == "arm"


async def maybe_refresh_oi_base(rest: BinanceFuturesREST, cfg: ProducerConfig, ctx: SymbolCtx) -> tuple[Optional[float], str]:
    if not cfg.enable_oi_filter:
        return None, "oi_filter_disabled"
    n = now_s()
    if n - ctx.last_oi_fetch_s < cfg.oi_refresh_sec:
        if len(ctx.oi_ring.d) > 0:
            return ctx.oi_ring.d[-1].oi, "oi_cached"
        return None, "oi_insufficient"
    try:
        data = await rest.open_interest(ctx.symbol)
        oi = _safe_float(data.get("openInterest"), None)
        if oi is None:
            return None, "oi_parse_error"
        ctx.oi_ring.add(ts_ms(), oi)
        ctx.last_oi_fetch_s = n
        return oi, "oi_fetched"
    except Exception:
        return None, "oi_fetch_error"


async def fetch_mark_price(rest: BinanceFuturesREST, symbol: str) -> Optional[float]:
    try:
        payload = await rest.premium_index(symbol)
    except Exception:
        return None
    if not isinstance(payload, dict):
        return None
    return _safe_float(payload.get("markPrice"), None)


async def build_oi_result(
    *,
    rest: BinanceFuturesREST,
    cfg: ProducerConfig,
    ctx: SymbolCtx,
    direction: str,
) -> OIResult:
    if not cfg.enable_oi_filter:
        return OIResult(
            ok=True,
            reason="oi_filter_disabled",
            oi_base=None,
            mark_price=None,
            oi_notional_usdt=None,
            oi_change_pct=None,
        )

    oi_base, fetch_reason = await maybe_refresh_oi_base(rest, cfg, ctx)
    mark_price = await fetch_mark_price(rest, ctx.symbol)
    oi_change_pct = ctx.oi_ring.change_pct(cfg.oi_window_minutes)
    oi_notional_usdt: Optional[float] = None
    if oi_base is not None and mark_price is not None and mark_price > 0:
        oi_notional_usdt = oi_base * mark_price

    if oi_base is None:
        return OIResult(
            ok=False,
            reason=fetch_reason,
            oi_base=None,
            mark_price=mark_price,
            oi_notional_usdt=None,
            oi_change_pct=oi_change_pct,
        )

    if cfg.oi_min_notional_usdt > 0:
        if oi_notional_usdt is None:
            return OIResult(
                ok=False,
                reason="oi_notional_missing",
                oi_base=oi_base,
                mark_price=mark_price,
                oi_notional_usdt=None,
                oi_change_pct=oi_change_pct,
            )
        if oi_notional_usdt < cfg.oi_min_notional_usdt:
            return OIResult(
                ok=False,
                reason=f"oi_notional_low|{oi_notional_usdt:.2f}<{cfg.oi_min_notional_usdt:.2f}",
                oi_base=oi_base,
                mark_price=mark_price,
                oi_notional_usdt=oi_notional_usdt,
                oi_change_pct=oi_change_pct,
            )

    if oi_change_pct is None:
        if cfg.oi_allow_insufficient:
            return OIResult(
                ok=True,
                reason="oi_insufficient_allowed",
                oi_base=oi_base,
                mark_price=mark_price,
                oi_notional_usdt=oi_notional_usdt,
                oi_change_pct=None,
            )
        return OIResult(
            ok=False,
            reason="oi_insufficient",
            oi_base=oi_base,
            mark_price=mark_price,
            oi_notional_usdt=oi_notional_usdt,
            oi_change_pct=None,
        )

    if direction == "LONG" and oi_change_pct < cfg.oi_min_change_pct:
        return OIResult(
            ok=False,
            reason=f"oi_change_low|{oi_change_pct:.2f}%",
            oi_base=oi_base,
            mark_price=mark_price,
            oi_notional_usdt=oi_notional_usdt,
            oi_change_pct=oi_change_pct,
        )
    if direction == "SHORT" and oi_change_pct > -cfg.oi_min_change_pct:
        return OIResult(
            ok=False,
            reason=f"oi_change_not_negative_enough|{oi_change_pct:.2f}%",
            oi_base=oi_base,
            mark_price=mark_price,
            oi_notional_usdt=oi_notional_usdt,
            oi_change_pct=oi_change_pct,
        )

    return OIResult(
        ok=True,
        reason="oi_ok",
        oi_base=oi_base,
        mark_price=mark_price,
        oi_notional_usdt=oi_notional_usdt,
        oi_change_pct=oi_change_pct,
    )


# -----------------------------
# Legacy direct execution path (fallback)
# -----------------------------
async def ensure_symbol_leverage(rest: BinanceFuturesREST, cfg: ProducerConfig, symbol: str) -> None:
    if cfg.dry_run:
        return
    _ = await rest.set_margin_type(symbol, cfg.isolated_margin)
    _ = await rest.set_leverage(symbol, cfg.leverage)


def calc_quantity(entry: float, notional: float, f: SymbolFilters) -> float:
    qty = notional / entry
    qty = round_step(qty, f.qty_step)
    if qty < f.qty_min:
        return 0.0
    return qty


def make_tp_sl_prices(entry: float, direction: str, cfg: ProducerConfig, f: SymbolFilters) -> tuple[float, float]:
    if direction == "LONG":
        tp = entry * (1.0 + cfg.tp_pct / 100.0)
        sl = entry * (1.0 - cfg.sl_pct / 100.0)
    else:
        tp = entry * (1.0 - cfg.tp_pct / 100.0)
        sl = entry * (1.0 + cfg.sl_pct / 100.0)
    return round_tick(tp, f.price_tick), round_tick(sl, f.price_tick)


def make_trailing_activation(entry: float, direction: str, cfg: ProducerConfig, f: SymbolFilters, last_price: float) -> float:
    if direction == "LONG":
        act = max(last_price * 1.001, entry * (1.0 + cfg.trail_activate_pct / 100.0))
    else:
        act = min(last_price * 0.999, entry * (1.0 - cfg.trail_activate_pct / 100.0))
    return round_tick(act, f.price_tick)


async def place_trade_legacy(
    *,
    rest: BinanceFuturesREST,
    cfg: ProducerConfig,
    state: dict[str, Any],
    state_path: str,
    state_lock: asyncio.Lock,
    ctx: SymbolCtx,
    direction: str,
    entry_price: float,
    feats: dict[str, float],
    funding_rate: Optional[float],
    oi_change_pct: Optional[float],
) -> None:
    sym = ctx.symbol
    qty_raw = cfg.usdt_notional_per_trade / max(entry_price, 1e-12)
    qty_s = floor_to_step(qty_raw, ctx.filters.qty_step)
    qty = float(qty_s)

    if cfg.usdt_notional_per_trade < cfg.min_entry_notional_usdt:
        print(
            f"[FILTER] {sym} {direction} min_notional qty={qty:.8f} last_price={entry_price:.8f} "
            f"notional={cfg.usdt_notional_per_trade:.4f} required_min={cfg.min_entry_notional_usdt:.4f}",
            flush=True,
        )
        async with state_lock:
            state.get("open", {}).pop(sym, None)
            save_state(state_path, state)
        return

    if qty <= 0:
        async with state_lock:
            state.get("open", {}).pop(sym, None)
            save_state(state_path, state)
        return

    side_entry = "BUY" if direction == "LONG" else "SELL"
    side_exit = "SELL" if direction == "LONG" else "BUY"

    tp_raw, sl_raw = make_tp_sl_prices(entry_price, direction, cfg, ctx.filters)
    act_raw = make_trailing_activation(entry_price, direction, cfg, ctx.filters, last_price=entry_price)
    tp_s = floor_to_step(tp_raw, ctx.filters.price_tick)
    sl_s = floor_to_step(sl_raw, ctx.filters.price_tick)
    act_s = floor_to_step(act_raw, ctx.filters.price_tick)
    tp = float(tp_s)
    sl = float(sl_s)
    act = float(act_s)

    print(
        f"[LEGACY] {sym} dir={direction} entry~{entry_price:.6f} qty={qty:.6f} "
        f"score=n/a funding={funding_rate if funding_rate is not None else 'n/a'} "
        f"oi_chg={oi_change_pct if oi_change_pct is not None else 'n/a'} "
        f"tp={tp:.6f} sl={sl:.6f} trail_act={act:.6f} dry={cfg.dry_run}",
        flush=True,
    )

    await ensure_symbol_leverage(rest, cfg, sym)

    if cfg.dry_run:
        async with state_lock:
            state.setdefault("open", {})[sym] = {
                "status": "OPEN",
                "ts": now_s(),
                "direction": direction,
                "entry": entry_price,
                "qty": qty,
                "tp": tp,
                "sl": sl,
                "trail_activate": act,
                "trail_callback": cfg.trail_callback_rate,
                "mode": "LEGACY_DRY_RUN",
            }
            save_state(state_path, state)
        return

    _ = await rest.cancel_all_algo_orders(sym)

    cid = f"phf-{direction.lower()}-{sym}-{now_s()}"
    entry_resp = await rest.new_order_market(sym, side_entry, qty_s, cid)
    if isinstance(entry_resp, dict) and entry_resp.get("ok") is False:
        print(f"[LEGACY] entry failed {sym}: {entry_resp}", flush=True)
        async with state_lock:
            state.get("open", {}).pop(sym, None)
            save_state(state_path, state)
        return

    sl_id = f"phf-sl-{sym}-{now_s()}"
    sl_resp = await rest.place_algo_conditional(
        symbol=sym,
        side=side_exit,
            order_type="STOP_MARKET",
            client_algo_id=sl_id,
            trigger_price=sl_s,
            quantity=qty_s,
            reduce_only=True,
            working_type=cfg.working_type,
        )

    tp_resp = None
    if cfg.enable_tp:
        tp_id = f"phf-tp-{sym}-{now_s()}"
        tp_resp = await rest.place_algo_conditional(
            symbol=sym,
            side=side_exit,
                order_type="TAKE_PROFIT_MARKET",
                client_algo_id=tp_id,
                trigger_price=tp_s,
                quantity=qty_s,
                reduce_only=True,
                working_type=cfg.working_type,
            )

    tr_resp = None
    if cfg.enable_trailing:
        tr_id = f"phf-tr-{sym}-{now_s()}"
        tr_resp = await rest.place_algo_conditional(
            symbol=sym,
            side=side_exit,
                order_type="TRAILING_STOP_MARKET",
                client_algo_id=tr_id,
                quantity=qty_s,
                reduce_only=True,
                activate_price=act_s,
                callback_rate=cfg.trail_callback_rate,
                working_type=cfg.working_type,
            )

    async with state_lock:
        state.setdefault("open", {})[sym] = {
            "status": "OPEN",
            "ts": now_s(),
            "direction": direction,
            "entry": entry_price,
            "qty": qty,
            "tp": tp,
            "sl": sl,
            "trail_activate": act,
            "trail_callback": cfg.trail_callback_rate,
            "entry_order": entry_resp,
            "sl_algo": sl_resp,
            "tp_algo": tp_resp,
            "trail_algo": tr_resp,
            "mode": "LEGACY_LIVE",
        }
        save_state(state_path, state)


async def cleanup_orphans_legacy(
    *,
    rest: BinanceFuturesREST,
    cfg: ProducerConfig,
    state: dict[str, Any],
    state_path: str,
    state_lock: asyncio.Lock,
) -> None:
    if cfg.dry_run:
        return

    async with state_lock:
        open_pos = dict(state.get("open", {}))

    pr = await rest.position_risk()
    if isinstance(pr, dict) and pr.get("ok") is False:
        return

    pos_amt: dict[str, float] = {}
    for p in pr:
        try:
            sym = str(p.get("symbol", "")).upper()
            amt = float(p.get("positionAmt", "0") or 0)
            pos_amt[sym] = amt
        except Exception:
            continue

    changed = False
    for sym in list(open_pos.keys()):
        amt = float(pos_amt.get(sym, 0.0))
        if abs(amt) < 1e-12:
            st = open_pos.get(sym, {})
            if st.get("status") == "PENDING" and (now_s() - int(st.get("ts", now_s()))) < 15:
                continue
            _ = await rest.cancel_all_algo_orders(sym)
            open_pos.pop(sym, None)
            changed = True

    try:
        oo = await rest.open_algo_orders(symbol=None)
        if isinstance(oo, dict) and oo.get("ok") is False:
            oo = []
    except Exception:
        oo = []

    by_sym: dict[str, list[dict[str, Any]]] = {}
    if isinstance(oo, list):
        for it in oo:
            sym = str(it.get("symbol", "")).upper()
            by_sym.setdefault(sym, []).append(it)

    for sym, orders in by_sym.items():
        amt = float(pos_amt.get(sym, 0.0))
        if abs(amt) < 1e-12 and orders:
            _ = await rest.cancel_all_algo_orders(sym)

    if changed:
        async with state_lock:
            state["open"] = open_pos
            save_state(state_path, state)


# -----------------------------
# Signal handling
# -----------------------------
async def fetch_spread_bps(rest: BinanceFuturesREST, symbol: str) -> float:
    try:
        bt = await rest.ticker_book(symbol)
        bid = float(bt.get("bidPrice", 0) or 0)
        ask = float(bt.get("askPrice", 0) or 0)
        return spread_bps_from_book(bid=bid, ask=ask)
    except Exception:
        return 9_999.0


async def enqueue_list(queue: RedisQueue, payload: str, queue_key: str) -> None:
    # RedisQueue.publish uses RPUSH. Consumers use BRPOP. This is FIFO.
    await queue.publish(payload)


async def log_queue_state(queue: RedisQueue, queue_key: str, label: str) -> None:
    try:
        key_type = await queue.client.type(queue_key)
        key_len = await queue.client.llen(queue_key) if key_type == "list" else 0
        print(
            f"[redis] {label}_key={queue_key} type={key_type} len={key_len} "
            "push=RPUSH consume=BRPOP",
            flush=True,
        )
    except Exception as exc:
        print(f"[redis] {label}_key={queue_key} inspect_error={exc}", flush=True)


def ret_pct(close: list[float], lookback: int) -> float:
    if lookback <= 0 or len(close) <= lookback:
        return 0.0
    base = close[-lookback - 1]
    last = close[-1]
    if base <= 0:
        return 0.0
    return (last / base - 1.0) * 100.0


def atr_proxy_pct(high: list[float], low: list[float], close: list[float], period: int = 14) -> float:
    if len(close) < period:
        return 0.0
    ranges: list[float] = []
    for i in range(-period, 0):
        if i == -len(close):
            prev_close = close[i]
        else:
            prev_close = close[i - 1]
        h = high[i]
        l = low[i]
        tr = max(h - l, abs(h - prev_close), abs(l - prev_close))
        ranges.append(max(0.0, tr))
    atr = sum(ranges) / float(len(ranges) or 1)
    denom = close[-1]
    if denom <= 0:
        return 0.0
    return (atr / denom) * 100.0


async def handle_signal(
    *,
    rest: BinanceFuturesREST,
    cfg: ProducerConfig,
    entry_queue: Optional[RedisQueue],
    watch_queue: Optional[RedisQueue],
    ai_store: Optional[PumpAIStore],
    state: dict[str, Any],
    state_path: str,
    state_lock: asyncio.Lock,
    ctx: SymbolCtx,
    direction: str,
    entry_price: float,
    feats: dict[str, float],
    funding_cache: FundingCache,
    cycle_stats: ProducerCycleStats,
) -> None:
    sym = ctx.symbol
    legacy_execute = cfg.execution_backend == "legacy_rest" or cfg.signal_mode == "legacy_execute"
    direct_mode = cfg.signal_mode == "direct" and not legacy_execute
    watch_pipeline = not legacy_execute and not direct_mode
    allow_direct_publish = direct_mode or cfg.signal_mode == "arm"
    ai_enabled = bool(cfg.ai_gatekeeper_enabled and watch_pipeline)

    async with state_lock:
        open_pos = state.get("open", {})
        cd = state.get("cooldown", {})
        if len(open_pos) >= cfg.max_open_positions:
            cycle_stats.mark_blocked("max_open_positions")
            return
        if sym in open_pos:
            cycle_stats.mark_blocked("already_open_or_pending")
            return
        if sym in cd and int(cd[sym]) > now_s():
            cycle_stats.mark_blocked("cooldown_active")
            return
        open_pos[sym] = {"status": "PENDING", "ts": now_s(), "direction": direction}
        state["open"] = open_pos
        save_state(state_path, state)

    try:
        funding = funding_result(sym, direction, cfg, funding_cache)
        oi = await build_oi_result(rest=rest, cfg=cfg, ctx=ctx, direction=direction)

        if watch_pipeline and _enforce_at_watch(cfg):
            if not funding.ok:
                cycle_stats.mark_blocked(f"funding_watch:{funding.reason}")
                print(
                    f"[WATCH_DROP] reason=funding_block|{funding.reason} sym={sym} dir={direction} score=n/a",
                    flush=True,
                )
                async with state_lock:
                    state.get("open", {}).pop(sym, None)
                    save_state(state_path, state)
                return
            if not oi.ok:
                cycle_stats.mark_blocked(f"oi_watch:{oi.reason}")
                print(
                    f"[WATCH_DROP] reason=oi_block|{oi.reason} sym={sym} dir={direction} score=n/a "
                    f"oi_base={oi.oi_base} mark={oi.mark_price} oi_notional={oi.oi_notional_usdt} "
                    f"oi_change_pct={oi.oi_change_pct}",
                    flush=True,
                )
                async with state_lock:
                    state.get("open", {}).pop(sym, None)
                    save_state(state_path, state)
                return

        _, high, low, close, _ = ctx.ring.as_lists()
        trigger_price = calc_trigger_price_directional(
            high,
            low,
            cfg.arm_high_lookback,
            cfg.arm_low_lookback,
            cfg.entry_buffer_pct,
            direction,
        )
        pump_lookback = cfg.exh_pump_lookback if cfg.setup_mode == "pump_exhaustion_short" else cfg.pump_recent_lookback
        recent_pump_pct = calc_recent_pump_pct(high, low, pump_lookback)
        spread_bps = await fetch_spread_bps(rest, sym)
        entry_distance_pct = calc_entry_distance_pct(entry_price, trigger_price)
        qty_hint = calc_quantity(entry_price, cfg.usdt_notional_per_trade, ctx.filters)

        score = score_signal(
            feats=feats,
            direction=direction,
            oi_change_pct=oi.oi_change_pct,
            funding_rate=funding.rate,
            spread_bps=spread_bps,
            recent_pump_pct=recent_pump_pct,
            setup_mode=cfg.setup_mode,
            pump_exhaustion_min_pct=cfg.exh_pump_min_pct,
            pump_exhaustion_max_pct=cfg.exh_pump_max_pct,
        )

        watch_veto_reasons = collect_veto_reasons(
            recent_pump_pct=recent_pump_pct,
            pump_skip_recent_pct=cfg.pump_skip_recent_pct,
            setup_mode=cfg.setup_mode,
            pump_exhaustion_min_pct=cfg.exh_pump_min_pct,
            pump_exhaustion_max_pct=cfg.exh_pump_max_pct,
            spread_bps=spread_bps,
            max_spread_bps=cfg.watch_spread_max_bps,
            quote_volume_24h=ctx.quote_volume_24h,
            min_quote_volume_24h=cfg.min_quote_vol_24h,
            entry_distance_pct=entry_distance_pct,
            max_entry_distance_pct=cfg.max_entry_distance_pct,
            direction=direction,
            funding_rate=funding.rate,
            oi_change_pct=oi.oi_change_pct,
            enforce_directional_alignment=False,
        )
        arm_veto_reasons = collect_veto_reasons(
            recent_pump_pct=recent_pump_pct,
            pump_skip_recent_pct=cfg.pump_skip_recent_pct,
            setup_mode=cfg.setup_mode,
            pump_exhaustion_min_pct=cfg.exh_pump_min_pct,
            pump_exhaustion_max_pct=cfg.exh_pump_max_pct,
            spread_bps=spread_bps,
            max_spread_bps=cfg.arm_spread_max_bps,
            quote_volume_24h=ctx.quote_volume_24h,
            min_quote_volume_24h=cfg.min_quote_vol_24h,
            entry_distance_pct=entry_distance_pct,
            max_entry_distance_pct=cfg.max_entry_distance_pct,
            direction=direction,
            funding_rate=funding.rate,
            oi_change_pct=oi.oi_change_pct,
            enforce_directional_alignment=True,
        )

        if direction == "SHORT" and not cfg.enable_shorts:
            watch_veto_reasons.append("shorts_disabled")
            arm_veto_reasons.append("shorts_disabled")

        filters_snapshot = {
            "funding": funding.rate,
            "funding_rate": funding.rate,
            "funding_ok": funding.ok,
            "funding_reason": funding.reason,
            "oi_ok": oi.ok,
            "oi_reason": oi.reason,
            "oi_source": oi.source,
            "oi_base": oi.oi_base,
            "oi_mark_price": oi.mark_price,
            "oi_notional_usdt": oi.oi_notional_usdt,
            "oi_change_pct": oi.oi_change_pct,
            "spread_bps": spread_bps,
            "watch_spread_max_bps": cfg.watch_spread_max_bps,
            "arm_spread_max_bps": cfg.arm_spread_max_bps,
            "quote_volume_24h": ctx.quote_volume_24h,
            "price_change_pct_24h": ctx.price_change_pct_24h,
            "recent_pump_pct": recent_pump_pct,
            "entry_distance_pct": entry_distance_pct,
            "watch_veto_reasons": list(watch_veto_reasons),
            "arm_veto_reasons": list(arm_veto_reasons),
            "watch_apply_veto": cfg.watch_apply_veto,
        }

        rsi_prev = rsi_last(close[:-1], 14) if len(close) > 20 else None
        features_for_ai: dict[str, Any] = {
            "spread_bps": spread_bps,
            "recent_pump_pct": recent_pump_pct,
            "entry_distance_pct": entry_distance_pct,
            "vol_ratio_watch": float(feats.get("volume_ratio", 0.0)),
            "vol_ratio_entry": float(feats.get("volume_ratio", 0.0)),
            "ret_1m_pct": float(feats.get("ret_1_pct", 0.0)),
            "ret_3m_pct": float(feats.get("ret_3_pct", ret_pct(close, 3))),
            "ret_5m_pct": float(feats.get("ret_5_pct", ret_pct(close, 5))),
            "rsi": float(feats.get("rsi_14", 50.0)),
            "rsi_slope": float(feats.get("rsi_slope", float(feats.get("rsi_14", 50.0)) - float(rsi_prev or feats.get("rsi_14", 50.0)))),
            "bb_pct_b": float(feats.get("bb_pct_b", 0.5)),
            "price_pos": float(feats.get("price_position", 0.5)),
            "price_change_pct_24h": float(ctx.price_change_pct_24h),
            "funding_rate": 0.0 if funding.rate is None else float(funding.rate),
            "oi_change_pct": 0.0 if oi.oi_change_pct is None else float(oi.oi_change_pct),
            "oi_notional_usdt": 0.0 if oi.oi_notional_usdt is None else float(oi.oi_notional_usdt),
            "atr_proxy_pct": atr_proxy_pct(high, low, close, 14),
            "btc_ret_1m_pct": 0.0,
            "score": score,
        }

        extra_short = cfg.short_extra_score if direction == "SHORT" else 0.0
        watch_score_threshold = cfg.ai_watch_score_min + extra_short
        arm_score_threshold = cfg.ai_arm_score_fallback + extra_short
        expires_at_utc_ms = ts_ms() + cfg.arm_ttl_sec * 1000
        cooldown_applied = False

        async def apply_symbol_cooldown() -> None:
            nonlocal cooldown_applied
            if cooldown_applied:
                return
            async with state_lock:
                cd = state.get("cooldown", {})
                cd[sym] = now_s() + cfg.cooldown_minutes * 60
                state["cooldown"] = cd
                save_state(state_path, state)
            cooldown_applied = True

        def arm_block_reasons() -> list[str]:
            reasons: list[str] = []
            reasons.extend(arm_veto_reasons)
            if _enforce_at_arm(cfg):
                if not funding.ok:
                    reasons.append(f"funding_arm_block|{funding.reason}")
                if cfg.require_oi_on_arm and not oi.ok:
                    reasons.append(f"oi_arm_block|{oi.reason}")
            if cfg.usdt_notional_per_trade < cfg.min_entry_notional_usdt:
                reasons.append(
                    f"min_notional|{cfg.usdt_notional_per_trade:.4f}<{cfg.min_entry_notional_usdt:.4f}"
                )
            if qty_hint <= 0:
                reasons.append("qty_below_min")
            dedup: list[str] = []
            seen: set[str] = set()
            for item in reasons:
                if item in seen:
                    continue
                seen.add(item)
                dedup.append(item)
            return dedup

        watch_event_candidate_id: str | None = None
        if watch_pipeline:
            if score < watch_score_threshold:
                debug_sampled = bool(
                    cfg.producer_debug_sample_rate > 0.0 and random.random() < cfg.producer_debug_sample_rate
                )
                if not debug_sampled:
                    cycle_stats.mark_blocked("watch_score_below_threshold")
                    print(
                        f"[WATCH_DROP] reason=score_below_watch_threshold sym={sym} dir={direction} score={score:.3f} "
                        f"watch_threshold={watch_score_threshold:.3f}",
                        flush=True,
                    )
                    async with state_lock:
                        state.get("open", {}).pop(sym, None)
                        save_state(state_path, state)
                    return
                print(
                    f"[WATCH_SAMPLE] reason=debug_sample_below_threshold sym={sym} dir={direction} "
                    f"score={score:.3f} watch_threshold={watch_score_threshold:.3f} "
                    f"sample_rate={cfg.producer_debug_sample_rate:.3f}",
                    flush=True,
                )

            if cfg.watch_apply_veto and watch_veto_reasons:
                for veto_reason in watch_veto_reasons:
                    cycle_stats.mark_blocked(f"watch_veto:{veto_reason}")
                print(
                    f"[WATCH_DROP] reason=watch_veto sym={sym} dir={direction} score={score:.3f} "
                    f"reasons={','.join(watch_veto_reasons)} spread_bps={spread_bps:.2f} "
                    f"recent_pump={recent_pump_pct:.2f}% entry_dist={entry_distance_pct:.3f}%",
                    flush=True,
                )
                async with state_lock:
                    state.get("open", {}).pop(sym, None)
                    save_state(state_path, state)
                return

            if watch_queue is not None:
                watch_event = build_arm_watch_event(
                    symbol=sym,
                    direction=direction,  # type: ignore[arg-type]
                    confidence=min(1.0, max(0.0, score)),
                    score=score,
                    notional_usdt=cfg.usdt_notional_per_trade,
                    leverage=cfg.leverage,
                    trigger_price=trigger_price,
                    max_entry_distance_pct=cfg.max_entry_distance_pct,
                    expires_at_utc_ms=expires_at_utc_ms,
                    sl_pct=cfg.sl_pct,
                    tp_pct=cfg.tp_pct,
                    enable_tp=cfg.enable_tp,
                    enable_trailing=cfg.enable_trailing,
                    trail_activate_pct=cfg.trail_activate_pct,
                    trail_callback_rate=cfg.trail_callback_rate,
                    working_type=cfg.working_type,  # type: ignore[arg-type]
                    ttl_sec=cfg.arm_ttl_sec,
                    filters_snapshot=filters_snapshot,
                    features=features_for_ai,
                    meta={
                        "entry_price": entry_price,
                        "qty_hint": qty_hint,
                        "source_mode": "watch",
                        "debug_sample": score < watch_score_threshold,
                    },
                )
                watch_event_candidate_id = watch_event.candidate_id
                await enqueue_list(watch_queue, watch_event.to_json(), cfg.redis_watch_queue_key)
                cycle_stats.mark_watch_published()
                print(
                    f"[WATCH_PUB] sym={sym} dir={direction} score={score:.3f} veto_count={len(watch_veto_reasons)} "
                    f"spread_bps={spread_bps:.2f} queue={cfg.redis_watch_queue_key} "
                    f"candidate_id={watch_event.candidate_id} trigger={trigger_price:.6f} ttl={cfg.arm_ttl_sec}s",
                    flush=True,
                )

                if ai_store is not None:
                    try:
                        ai_store.upsert_candidate(
                            candidate_id=watch_event.candidate_id,
                            ts_ms=watch_event.ts_utc_ms,
                            symbol=sym,
                            direction=direction,
                            score=score,
                            features=features_for_ai,
                            trigger_price=trigger_price,
                            raw_json=watch_event.to_json(),
                        )
                    except Exception as db_exc:
                        print(f"[AI_DB] candidate write failed candidate_id={watch_event.candidate_id} err={db_exc}", flush=True)
            else:
                cycle_stats.mark_blocked("watch_queue_missing")
                print(
                    f"[WATCH_DROP] reason=watch_queue_missing sym={sym} dir={direction} score={score:.3f}",
                    flush=True,
                )
            await apply_symbol_cooldown()
        elif direct_mode:
            print(
                f"[WATCH_BYPASS] mode=direct sym={sym} dir={direction} "
                f"signals_queue={cfg.redis_queue_key} watch_queue={cfg.redis_watch_queue_key}",
                flush=True,
            )
            await apply_symbol_cooldown()

        if watch_pipeline and ai_enabled:
            # Shadow mode keeps existing ARM_ENTRY flow active.
            if (
                cfg.signal_mode == "arm"
                and not cfg.ai_enforce
                and entry_queue is not None
                and score >= arm_score_threshold
            ):
                arm_reasons = arm_block_reasons()
                if arm_reasons:
                    for arm_reason in arm_reasons:
                        cycle_stats.mark_blocked(f"arm_block:{arm_reason}")
                    print(
                        f"[ARM_BLOCK] sym={sym} dir={direction} score={score:.3f} reasons={','.join(arm_reasons)}",
                        flush=True,
                    )
                    async with state_lock:
                        state.get("open", {}).pop(sym, None)
                        save_state(state_path, state)
                    return
                entry_event = build_arm_entry_event(
                    symbol=sym,
                    direction=direction,  # type: ignore[arg-type]
                    confidence=min(1.0, max(0.0, score)),
                    score=score,
                    notional_usdt=cfg.usdt_notional_per_trade,
                    leverage=cfg.leverage,
                    trigger_price=trigger_price,
                    max_entry_distance_pct=cfg.max_entry_distance_pct,
                    expires_at_utc_ms=expires_at_utc_ms,
                    sl_pct=cfg.sl_pct,
                    tp_pct=cfg.tp_pct,
                    enable_tp=cfg.enable_tp,
                    enable_trailing=cfg.enable_trailing,
                    trail_activate_pct=cfg.trail_activate_pct,
                    trail_callback_rate=cfg.trail_callback_rate,
                    working_type=cfg.working_type,  # type: ignore[arg-type]
                    filters_snapshot=filters_snapshot,
                    meta={
                        "features": features_for_ai,
                        "entry_price": entry_price,
                        "qty_hint": qty_hint,
                        "candidate_id": watch_event_candidate_id,
                        "ai_shadow": True,
                    },
                    signal_id=watch_event_candidate_id,
                )
                await enqueue_list(entry_queue, entry_event.to_json(), cfg.redis_queue_key)
                cycle_stats.mark_signal_published()
                print(
                    f"[SIGNAL_PUB] mode=shadow signal_id={entry_event.signal_id} symbol={sym} dir={direction} "
                    f"score={score:.3f} trigger={trigger_price:.6f}",
                    flush=True,
                )

            if not legacy_execute:
                async with state_lock:
                    state.get("open", {}).pop(sym, None)
                    save_state(state_path, state)
                return

        elif allow_direct_publish and not ai_enabled and not legacy_execute:
            if entry_queue is None:
                raise RuntimeError("entry queue is not initialized for ARM publish mode")

            if score < arm_score_threshold:
                cycle_stats.mark_blocked("arm_score_below_threshold")
                print(
                    f"[ARM_BLOCK] sym={sym} dir={direction} score={score:.3f} reason=score<{arm_score_threshold:.3f}",
                    flush=True,
                )
                async with state_lock:
                    state.get("open", {}).pop(sym, None)
                    save_state(state_path, state)
                return

            arm_reasons = arm_block_reasons()
            if arm_reasons:
                for arm_reason in arm_reasons:
                    cycle_stats.mark_blocked(f"arm_block:{arm_reason}")
                print(
                    f"[ARM_BLOCK] sym={sym} dir={direction} score={score:.3f} reasons={','.join(arm_reasons)}",
                    flush=True,
                )
                async with state_lock:
                    state.get("open", {}).pop(sym, None)
                    save_state(state_path, state)
                return

            event = build_arm_entry_event(
                symbol=sym,
                direction=direction,  # type: ignore[arg-type]
                confidence=min(1.0, max(0.0, score)),
                score=score,
                notional_usdt=cfg.usdt_notional_per_trade,
                leverage=cfg.leverage,
                trigger_price=trigger_price,
                max_entry_distance_pct=cfg.max_entry_distance_pct,
                expires_at_utc_ms=expires_at_utc_ms,
                sl_pct=cfg.sl_pct,
                tp_pct=cfg.tp_pct,
                enable_tp=cfg.enable_tp,
                enable_trailing=cfg.enable_trailing,
                trail_activate_pct=cfg.trail_activate_pct,
                trail_callback_rate=cfg.trail_callback_rate,
                working_type=cfg.working_type,  # type: ignore[arg-type]
                filters_snapshot=filters_snapshot,
                meta={"features": features_for_ai, "entry_price": entry_price, "qty_hint": qty_hint},
            )
            await enqueue_list(entry_queue, event.to_json(), cfg.redis_queue_key)
            cycle_stats.mark_signal_published()
            signal_mode_label = "direct" if direct_mode else "arm_no_ai"
            print(
                f"[SIGNAL_PUB] mode={signal_mode_label} signal_id={event.signal_id} symbol={sym} dir={direction} "
                f"score={score:.3f} trigger={trigger_price:.6f} ttl={cfg.arm_ttl_sec}s",
                flush=True,
            )

            if not legacy_execute:
                async with state_lock:
                    state.get("open", {}).pop(sym, None)
                    save_state(state_path, state)
                return

        if legacy_execute:
            arm_reasons = arm_block_reasons()
            if arm_reasons:
                for arm_reason in arm_reasons:
                    cycle_stats.mark_blocked(f"arm_block:{arm_reason}")
                print(
                    f"[ARM_BLOCK] sym={sym} dir={direction} score={score:.3f} reasons={','.join(arm_reasons)}",
                    flush=True,
                )
                async with state_lock:
                    state.get("open", {}).pop(sym, None)
                    save_state(state_path, state)
                return
            await apply_symbol_cooldown()
            await place_trade_legacy(
                rest=rest,
                cfg=cfg,
                state=state,
                state_path=state_path,
                state_lock=state_lock,
                ctx=ctx,
                direction=direction,
                entry_price=entry_price,
                feats=feats,
                funding_rate=funding.rate,
                oi_change_pct=oi.oi_change_pct,
            )
        else:
            async with state_lock:
                state.get("open", {}).pop(sym, None)
                save_state(state_path, state)

    except Exception as exc:
        cycle_stats.mark_blocked("signal_error")
        print(f"[SIGNAL] ERROR {sym}: {exc}", flush=True)
        async with state_lock:
            state.get("open", {}).pop(sym, None)
            save_state(state_path, state)


# -----------------------------
# WS consumer
# -----------------------------
def chunked(lst: list[str], n: int) -> list[list[str]]:
    return [lst[i : i + n] for i in range(0, len(lst), n)]


async def ws_consume_market_chunk(
    *,
    cfg: ProducerConfig,
    symbols: list[str],
    sym_ctxs: dict[str, SymbolCtx],
    rest: BinanceFuturesREST,
    entry_queue: Optional[RedisQueue],
    watch_queue: Optional[RedisQueue],
    ai_store: Optional[PumpAIStore],
    state: dict[str, Any],
    state_path: str,
    state_lock: asyncio.Lock,
    trade_lock: asyncio.Lock,
    funding_cache: FundingCache,
    cycle_stats: ProducerCycleStats,
    chunk_id: int,
) -> None:
    streams = "/".join(kline_stream_name(s, cfg.interval) for s in symbols)
    url = f"{cfg.ws_base}/stream?streams={streams}"

    backoff = cfg.ws_reconnect_min
    while True:
        try:
            print(f"[ws:{chunk_id}] connecting streams={len(symbols)}", flush=True)
            async with websockets.connect(url, ping_interval=180, ping_timeout=600, max_queue=2048) as ws:
                print(f"[ws:{chunk_id}] connected", flush=True)
                backoff = cfg.ws_reconnect_min

                async for msg in ws:
                    try:
                        payload = json.loads(msg)
                        data = payload.get("data", payload)
                        if not isinstance(data, dict) or data.get("e") != "kline":
                            continue
                        k = data.get("k", {})
                        if not isinstance(k, dict) or not k.get("x", False):
                            continue

                        sym = str(k.get("s", "")).upper()
                        ctx = sym_ctxs.get(sym)
                        if not ctx:
                            continue

                        c = Candle(
                            open_time=int(k.get("t")),
                            open=float(k.get("o")),
                            high=float(k.get("h")),
                            low=float(k.get("l")),
                            close=float(k.get("c")),
                            volume=float(k.get("v")),
                            close_time=int(k.get("T")),
                        )
                        ctx.ring.append(c)

                        feats = compute_features(ctx.ring)
                        if not feats:
                            cycle_stats.mark_blocked("features_not_ready")
                            continue
                        cycle_stats.mark_scanned()

                        cd = state.get("cooldown", {})
                        ns = now_s()
                        for s in list(cd.keys()):
                            if int(cd.get(s, 0)) <= ns:
                                cd.pop(s, None)
                        state["cooldown"] = cd

                        if cfg.enable_oi_filter and feats["volume_ratio"] >= cfg.thr_vol_ratio_watch:
                            await maybe_refresh_oi_base(rest, cfg, ctx)

                        arm_detection_mode = cfg.signal_mode in {"watch", "arm", "direct"} or cfg.execution_backend == "nautilus"
                        if arm_detection_mode:
                            if cfg.setup_mode == "pump_exhaustion_short":
                                _, high_arr, low_arr, _, _ = ctx.ring.as_lists()
                                pump_exh_pct = calc_recent_pump_pct(high_arr, low_arr, cfg.exh_pump_lookback)
                                long_ready = False
                                long_reason = "setup_mode_short_only"
                                short_ready, short_reason = evaluate_pump_exhaustion_short_setup(
                                    feats,
                                    pump_exh_pct,
                                    ctx.price_change_pct_24h,
                                    cfg,
                                )
                            else:
                                long_ready, long_reason = evaluate_pre_pump_setup(feats, cfg)
                                short_ready, short_reason = evaluate_pre_dump_setup(feats, cfg)
                        else:
                            long_ready = is_entry_trigger(feats, "LONG", cfg)
                            short_ready = is_entry_trigger(feats, "SHORT", cfg)
                            long_reason = "entry_not_ready"
                            short_reason = "entry_not_ready"

                        if cfg.short_only or cfg.setup_mode == "pump_exhaustion_short":
                            if not short_ready:
                                cycle_stats.mark_blocked(f"watch_gate_short:{short_reason}")
                                continue
                            direction = "SHORT"
                        else:
                            direction = "LONG"
                            if cfg.enable_shorts and short_ready:
                                direction = "SHORT"
                            elif long_ready:
                                direction = "LONG"
                            else:
                                cycle_stats.mark_blocked(f"watch_gate_long:{long_reason}")
                                if cfg.enable_shorts:
                                    cycle_stats.mark_blocked(f"watch_gate_short:{short_reason}")
                                continue

                        cycle_stats.mark_candidate_built()

                        async with trade_lock:
                            await handle_signal(
                                rest=rest,
                                cfg=cfg,
                                entry_queue=entry_queue,
                                watch_queue=watch_queue,
                                ai_store=ai_store,
                                state=state,
                                state_path=state_path,
                                state_lock=state_lock,
                                ctx=ctx,
                                direction=direction,
                                entry_price=float(feats["close"]),
                                feats=feats,
                                funding_cache=funding_cache,
                                cycle_stats=cycle_stats,
                            )

                    except Exception as inner_exc:
                        print(f"[ws:{chunk_id}] message error: {inner_exc}", flush=True)
                        continue

        except Exception as exc:
            print(f"[ws:{chunk_id}] disconnected/error: {exc}. reconnect in {backoff:.1f}s", flush=True)
            await asyncio.sleep(backoff)
            backoff = min(cfg.ws_reconnect_max, backoff * 1.8)


# -----------------------------
# Optional user stream (legacy)
# -----------------------------
async def user_stream_task(rest: BinanceFuturesREST, cfg: ProducerConfig) -> None:
    if cfg.dry_run or not cfg.enable_user_stream:
        return
    if not cfg.api_key or not cfg.api_secret:
        return

    lk = await rest.listen_key_new()
    if isinstance(lk, dict) and lk.get("ok") is False:
        print(f"[userstream] listenKey error: {lk}", flush=True)
        return
    listen_key = lk.get("listenKey")
    if not listen_key:
        print("[userstream] listenKey missing", flush=True)
        return

    ws_url = f"{cfg.ws_base}/ws/{listen_key}"
    print(f"[userstream] connecting {ws_url}", flush=True)

    async def keepalive() -> None:
        while True:
            await asyncio.sleep(30 * 60)
            res = await rest.listen_key_keepalive(listen_key)
            if isinstance(res, dict) and res.get("ok") is False:
                print(f"[userstream] keepalive error: {res}", flush=True)

    async def consume() -> None:
        try:
            async with websockets.connect(ws_url, ping_interval=180, ping_timeout=600) as ws:
                async for msg in ws:
                    try:
                        data = json.loads(msg)
                        et = data.get("e")
                        if et in ("ACCOUNT_UPDATE", "ORDER_TRADE_UPDATE", "ALGO_UPDATE"):
                            print(f"[userstream] {et}", flush=True)
                    except Exception:
                        continue
        except Exception as exc:
            print(f"[userstream] error: {exc}", flush=True)

    await asyncio.gather(keepalive(), consume())


# -----------------------------
# Main
# -----------------------------
async def main() -> None:
    cfg = load_producer_config()
    legacy_execute = cfg.execution_backend == "legacy_rest" or cfg.signal_mode == "legacy_execute"
    direct_mode = cfg.signal_mode == "direct" and not legacy_execute
    watch_pipeline = not legacy_execute and not direct_mode
    ai_enabled = bool(cfg.ai_gatekeeper_enabled and watch_pipeline)

    print(
        f"[producer] start backend={cfg.execution_backend} signal_mode={cfg.signal_mode} "
        f"setup_mode={cfg.setup_mode} short_only={cfg.short_only} "
        f"watch_pipeline={watch_pipeline} direct_mode={direct_mode} "
        f"legacy_execute={legacy_execute} ai_enabled={ai_enabled} "
        f"ai_enforce={cfg.ai_enforce} testnet={cfg.futures_testnet} dry={cfg.dry_run}",
        flush=True,
    )
    print(
        f"[producer] redis_keys signal_mode={cfg.signal_mode} redis_url={cfg.redis_url} "
        f"watch_key={cfg.redis_watch_queue_key} signals_key={cfg.redis_queue_key}",
        flush=True,
    )
    print(
        f"[producer_cfg] AI_WATCH_SCORE_MIN={cfg.ai_watch_score_min:.3f} "
        f"AI_MIN_PUMP_PROB_ARM={cfg.ai_min_pump_prob_arm:.3f} "
        f"PUMP_THR_VOL_RATIO_WATCH={cfg.thr_vol_ratio_watch:.3f} "
        f"SIGNAL_MODE={cfg.signal_mode} "
        f"REDIS_WATCH_QUEUE_KEY={cfg.redis_watch_queue_key} "
        f"REDIS_QUEUE_KEY={cfg.redis_queue_key}",
        flush=True,
    )
    print(
        f"[producer] arm_settings score_min={cfg.score_min_arm:.3f} arm_spread_max_bps={cfg.arm_spread_max_bps:.3f} "
        f"watch_apply_veto={cfg.watch_apply_veto} watch_spread_max_bps={cfg.watch_spread_max_bps:.3f} "
        f"recent_pump_max_pct={cfg.pump_skip_recent_pct:.3f} ttl_sec={cfg.arm_ttl_sec} "
        f"entry_buffer_pct={cfg.entry_buffer_pct:.3f} "
        f"lookback_high={cfg.arm_high_lookback} lookback_low={cfg.arm_low_lookback} "
        f"entry_max_distance_pct={cfg.max_entry_distance_pct:.3f} "
        f"min_entry_notional_usdt={cfg.min_entry_notional_usdt:.3f}",
        flush=True,
    )
    if cfg.setup_mode == "pump_exhaustion_short":
        print(
            f"[producer] exhaustion_cfg pump_lb={cfg.exh_pump_lookback} "
            f"pump_pct=[{cfg.exh_pump_min_pct:.2f},{cfg.exh_pump_max_pct:.2f}] "
            f"min_24h_change={cfg.exh_min_24h_change_pct:.2f} rsi_min={cfg.exh_rsi_min:.2f} "
            f"price_pos_min={cfg.exh_price_pos_min:.3f} bb_pct_b_min={cfg.exh_bb_pct_b_min:.3f} "
            f"ret1_max={cfg.exh_ret_1m_max_pct:.3f} ret5_min={cfg.exh_ret_5m_min_pct:.3f} "
            f"upper_wick_min={cfg.exh_upper_wick_ratio_min:.3f} close_pos_max={cfg.exh_close_pos_max:.3f} "
            f"require_rsi_slope_neg={cfg.exh_require_rsi_slope_neg}",
            flush=True,
        )
    print(
        f"[producer] ai_settings watch_score_min={cfg.ai_watch_score_min:.3f} "
        f"arm_score_fallback={cfg.ai_arm_score_fallback:.3f} watch_queue={cfg.redis_watch_queue_key} "
        f"entry_queue={cfg.redis_queue_key} ai_data_path={cfg.ai_data_path}",
        flush=True,
    )
    print(
        f"[producer] oi_settings enable_oi_filter={cfg.enable_oi_filter} "
        f"enforce_stage={cfg.oi_enforce_stage} require_oi_on_arm={cfg.require_oi_on_arm} "
        f"min_oi_notional_usdt={cfg.oi_min_notional_usdt:.3f} "
        f"min_oi_change_pct={cfg.oi_min_change_pct:.3f}",
        flush=True,
    )

    if legacy_execute and not cfg.dry_run and (not cfg.api_key or not cfg.api_secret):
        raise SystemExit("Legacy execution enabled but BINANCE_API_KEY/BINANCE_API_SECRET are missing")

    state = load_state(cfg.state_path)
    if not legacy_execute and state.get("open"):
        state["open"] = {}
        save_state(cfg.state_path, state)

    state_lock = asyncio.Lock()
    trade_lock = asyncio.Lock()
    cycle_stats = ProducerCycleStats()

    entry_queue: Optional[RedisQueue] = None
    watch_queue: Optional[RedisQueue] = None
    if not legacy_execute:
        entry_queue = RedisQueue(redis_url=cfg.redis_url, queue_key=cfg.redis_queue_key)
        await entry_queue.connect_with_retry()
        await log_queue_state(entry_queue, cfg.redis_queue_key, "signals")
    if watch_pipeline:
        watch_queue = RedisQueue(redis_url=cfg.redis_url, queue_key=cfg.redis_watch_queue_key)
        await watch_queue.connect_with_retry()
        await log_queue_state(watch_queue, cfg.redis_watch_queue_key, "watch")

    ai_store: Optional[PumpAIStore] = None
    if watch_pipeline:
        try:
            ai_store = PumpAIStore(cfg.ai_data_path)
            print(f"[producer] ai_store ready path={cfg.ai_data_path}", flush=True)
        except Exception as exc:
            print(f"[producer] ai_store init failed path={cfg.ai_data_path} err={exc}", flush=True)
            ai_store = None

    async with httpx.AsyncClient() as client:
        rest = BinanceFuturesREST(
            client=client,
            key=cfg.api_key,
            secret=cfg.api_secret,
            base=cfg.rest_base,
            timeout=cfg.http_timeout,
            working_type_default=cfg.working_type,
        )
        await rest.ping_time_sync()

        exch = await rest.exchange_info()
        symbols_info = {
            s.get("symbol", "").upper(): s
            for s in exch.get("symbols", [])
            if isinstance(s, dict)
        }

        universe = await build_universe(rest, cfg)
        symbols = [u["symbol"] for u in universe if u["symbol"] in symbols_info]
        quote_vol_map = {u["symbol"]: float(u["quoteVolume"]) for u in universe}
        price_change_24h_map = {u["symbol"]: float(u.get("priceChangePercent", 0.0)) for u in universe}

        state["last_universe"] = symbols
        save_state(cfg.state_path, state)

        print(
            f"[universe] selected {len(symbols)} symbols topN={cfg.universe_top_n} minQVol={cfg.min_quote_vol_24h}",
            flush=True,
        )
        cycle_stats.set_universe(len(symbols))

        sym_ctxs: dict[str, SymbolCtx] = {}
        for sym in symbols:
            f = parse_symbol_filters(symbols_info[sym])
            sym_ctxs[sym] = SymbolCtx(
                symbol=sym,
                filters=f,
                ring=Ring(cfg.klines_limit),
                oi_ring=OIRing(),
                quote_volume_24h=quote_vol_map.get(sym, 0.0),
                price_change_pct_24h=price_change_24h_map.get(sym, 0.0),
            )

        sem = asyncio.Semaphore(12)

        async def warm_one(sym: str) -> None:
            async with sem:
                try:
                    await warmup_klines(rest, cfg, sym, sym_ctxs[sym].ring)
                except Exception as exc:
                    print(f"[warmup] {sym} failed: {exc}", flush=True)

        await asyncio.gather(*(warm_one(s) for s in symbols))
        ready = sum(1 for s in symbols if len(sym_ctxs[s].ring) >= 60)
        print(f"[warmup] ready={ready}/{len(symbols)}", flush=True)

        funding_cache = FundingCache(m={})
        stop_evt = asyncio.Event()
        tasks: list[asyncio.Task] = []
        tasks.append(asyncio.create_task(funding_refresher(rest, cfg, funding_cache, stop_evt)))

        async def producer_cycle_reporter() -> None:
            last_watch_publish_monotonic = time.monotonic()
            last_watch_warn_monotonic = 0.0
            while not stop_evt.is_set():
                await asyncio.sleep(30)
                snap = cycle_stats.snapshot_and_reset()
                dropped = snap.get("dropped_by_reason", {})
                top_drops = snap["blocked_top"][:3]
                dropped_summary = ",".join(f"{k}:{v}" for k, v in top_drops) if top_drops else "none"
                print(
                    f"[producer_stats] scanned={snap['scanned_count']} universe={snap['universe_selected']} "
                    f"built={snap['candidates_built']} watch_published={snap['watch_published']} "
                    f"signal_published={snap['signal_published']} dropped_by_reason={json.dumps(dropped, sort_keys=True)} "
                    f"watch_threshold={cfg.ai_watch_score_min:.3f} "
                    f"top_drops=[{dropped_summary}]",
                    flush=True,
                )
                if snap["watch_published"] > 0:
                    last_watch_publish_monotonic = time.monotonic()
                    continue
                if not watch_pipeline:
                    continue
                no_watch_for = time.monotonic() - last_watch_publish_monotonic
                if (
                    no_watch_for >= 120.0
                    and snap["scanned_count"] > 0
                    and (time.monotonic() - last_watch_warn_monotonic) >= 60.0
                ):
                    top_reason_text = ",".join(f"{k}:{v}" for k, v in top_drops) if top_drops else "none"
                    print(
                        f"[producer_warn] watch_published_zero_for_sec={int(no_watch_for)} "
                        f"top_drops=[{top_reason_text}] thresholds="
                        f"watch_score_min={cfg.ai_watch_score_min:.3f},watch_spread_max_bps={cfg.watch_spread_max_bps:.3f},"
                        f"arm_spread_max_bps={cfg.arm_spread_max_bps:.3f},recent_pump_max_pct={cfg.pump_skip_recent_pct:.3f},"
                        f"entry_max_distance_pct={cfg.max_entry_distance_pct:.3f},oi_stage={cfg.oi_enforce_stage}",
                        flush=True,
                    )
                    last_watch_warn_monotonic = time.monotonic()

        tasks.append(asyncio.create_task(producer_cycle_reporter()))

        if legacy_execute:
            async def periodic_cleanup_task() -> None:
                while True:
                    try:
                        await cleanup_orphans_legacy(
                            rest=rest,
                            cfg=cfg,
                            state=state,
                            state_path=cfg.state_path,
                            state_lock=state_lock,
                        )
                    except Exception as exc:
                        print(f"[cleanup] error: {exc}", flush=True)
                    await asyncio.sleep(max(15, cfg.pump_cleanup_interval_sec))

            tasks.append(asyncio.create_task(periodic_cleanup_task()))

        chunks = chunked(symbols, max(1, cfg.ws_max_streams_per_conn))
        for i, ch in enumerate(chunks):
            tasks.append(
                asyncio.create_task(
                    ws_consume_market_chunk(
                        cfg=cfg,
                        symbols=ch,
                        sym_ctxs=sym_ctxs,
                        rest=rest,
                        entry_queue=entry_queue,
                        watch_queue=watch_queue,
                        ai_store=ai_store,
                        state=state,
                        state_path=cfg.state_path,
                        state_lock=state_lock,
                        trade_lock=trade_lock,
                        funding_cache=funding_cache,
                        cycle_stats=cycle_stats,
                        chunk_id=i,
                    )
                )
            )

        if legacy_execute and cfg.enable_user_stream:
            tasks.append(asyncio.create_task(user_stream_task(rest, cfg)))

        try:
            await asyncio.gather(*tasks)
        finally:
            stop_evt.set()
            if watch_queue is not None:
                await watch_queue.close()
            if entry_queue is not None:
                await entry_queue.close()
            if ai_store is not None:
                ai_store.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("bye", flush=True)
