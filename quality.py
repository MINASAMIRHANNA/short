#!/usr/bin/env python3
from __future__ import annotations

import math
from typing import Optional


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def normalize(value: float, lo: float, hi: float) -> float:
    if hi <= lo:
        return 0.0
    return clamp01((value - lo) / (hi - lo))


def calc_recent_pump_pct(high: list[float], low: list[float], lookback: int) -> float:
    if lookback <= 1:
        return 0.0
    if len(high) < lookback or len(low) < lookback:
        return 0.0
    h = max(high[-lookback:])
    l = min(low[-lookback:])
    if l <= 0:
        return 0.0
    return (h / l - 1.0) * 100.0


def calc_trigger_price(high: list[float], lookback: int, entry_buffer_pct: float) -> float:
    if not high:
        return 0.0
    lb = min(max(1, lookback), len(high))
    trigger = max(high[-lb:]) * (1.0 + entry_buffer_pct / 100.0)
    return float(trigger)


def calc_trigger_price_directional(
    high: list[float],
    low: list[float],
    lookback_high: int,
    lookback_low: int,
    entry_buffer_pct: float,
    direction: str,
) -> float:
    if direction == "SHORT":
        if not low:
            return 0.0
        lb_low = min(max(1, lookback_low), len(low))
        trigger = min(low[-lb_low:]) * (1.0 - entry_buffer_pct / 100.0)
        return float(trigger)
    return calc_trigger_price(high, lookback_high, entry_buffer_pct)


def calc_entry_distance_pct(last_price: float, trigger_price: float) -> float:
    if last_price <= 0:
        return 999.0
    return abs(trigger_price / last_price - 1.0) * 100.0


def spread_bps_from_book(bid: float, ask: float) -> float:
    if bid <= 0 or ask <= 0 or ask < bid:
        return 9_999.0
    mid = (ask + bid) / 2.0
    if mid <= 0:
        return 9_999.0
    return ((ask - bid) / mid) * 10_000.0


def score_signal(
    *,
    feats: dict[str, float],
    direction: str,
    oi_change_pct: Optional[float],
    funding_rate: Optional[float],
    spread_bps: float,
    recent_pump_pct: float,
    setup_mode: str = "pre_pump",
    pump_exhaustion_min_pct: float = 2.5,
    pump_exhaustion_max_pct: float = 15.0,
) -> float:
    vol_score = normalize(feats.get("volume_ratio", 0.0), 1.4, 4.0)
    rsi = feats.get("rsi_14", 50.0)
    bb = feats.get("bb_pct_b", 0.5)
    pos = feats.get("price_position", 0.5)
    macd = feats.get("macd_histogram", 0.0)

    if direction == "LONG":
        rsi_score = 1.0 - abs(rsi - 62.0) / 30.0
        structure = 0.5 * clamp01(bb) + 0.5 * clamp01(pos)
        macd_score = clamp01(0.5 + math.tanh(macd * 200.0) * 0.5)
        oi_score = 0.5 if oi_change_pct is None else normalize(oi_change_pct, 0.0, 10.0)
        funding_penalty = 0.0 if funding_rate is None else normalize(abs(funding_rate), 0.001, 0.01)
    else:
        rsi_score = 1.0 - abs((100.0 - rsi) - 62.0) / 30.0
        structure = 0.5 * (1.0 - clamp01(bb)) + 0.5 * (1.0 - clamp01(pos))
        macd_score = clamp01(0.5 + math.tanh(-macd * 200.0) * 0.5)
        oi_score = 0.4 if oi_change_pct is None else normalize(-oi_change_pct, 0.0, 10.0)
        funding_penalty = 0.0 if funding_rate is None else normalize(max(0.0, -funding_rate), 0.0005, 0.008)

    rsi_score = clamp01(rsi_score)
    spread_penalty = normalize(spread_bps, 3.0, 15.0)
    pump_bonus = 0.0
    if setup_mode == "pump_exhaustion_short":
        band_lo = min(pump_exhaustion_min_pct, pump_exhaustion_max_pct)
        band_hi = max(pump_exhaustion_min_pct, pump_exhaustion_max_pct)
        if band_hi > band_lo and band_lo <= recent_pump_pct <= band_hi:
            band_mid = (band_lo + band_hi) / 2.0
            half_band = max((band_hi - band_lo) / 2.0, 1e-9)
            pump_bonus = 1.0 - min(1.0, abs(recent_pump_pct - band_mid) / half_band)
        elif band_hi <= band_lo and recent_pump_pct >= band_lo:
            pump_bonus = 1.0
        pump_penalty = 0.0
    else:
        pump_penalty = normalize(recent_pump_pct, 0.8, 3.0)

    base = (
        0.28 * vol_score
        + 0.18 * rsi_score
        + 0.18 * structure
        + 0.14 * macd_score
        + 0.12 * oi_score
        + 0.10 * (1.0 - spread_penalty)
    )
    if setup_mode == "pump_exhaustion_short":
        base = min(1.0, base + 0.10 * pump_bonus)
    penalty = 0.50 * pump_penalty + 0.30 * funding_penalty + 0.20 * spread_penalty
    return clamp01(base * (1.0 - penalty))


def collect_veto_reasons(
    *,
    recent_pump_pct: float,
    pump_skip_recent_pct: float,
    setup_mode: str = "pre_pump",
    pump_exhaustion_min_pct: float = 2.5,
    pump_exhaustion_max_pct: float = 15.0,
    spread_bps: float,
    max_spread_bps: float,
    quote_volume_24h: float,
    min_quote_volume_24h: float,
    entry_distance_pct: float,
    max_entry_distance_pct: float,
    direction: str,
    funding_rate: Optional[float],
    oi_change_pct: Optional[float],
    enforce_directional_alignment: bool = True,
) -> list[str]:
    reasons: list[str] = []
    if setup_mode == "pump_exhaustion_short":
        pump_min = min(pump_exhaustion_min_pct, pump_exhaustion_max_pct)
        pump_max = max(pump_exhaustion_min_pct, pump_exhaustion_max_pct)
        if recent_pump_pct < pump_min:
            reasons.append(f"exh_pump_pct<{pump_min:.2f}")
        if recent_pump_pct > pump_max:
            reasons.append(f"exh_pump_pct>{pump_max:.2f}")
    else:
        if recent_pump_pct > pump_skip_recent_pct:
            reasons.append(f"recent_pump_pct>{pump_skip_recent_pct:.2f}")
    if spread_bps > max_spread_bps:
        reasons.append(f"spread_bps>{max_spread_bps:.2f}")
    if quote_volume_24h < min_quote_volume_24h:
        reasons.append(f"quote_volume_24h<{min_quote_volume_24h:.0f}")
    if entry_distance_pct > max_entry_distance_pct:
        reasons.append(f"entry_distance_pct>{max_entry_distance_pct:.2f}")

    # Shorts are stricter and require directional alignment with funding + OI.
    if direction == "SHORT" and enforce_directional_alignment:
        if funding_rate is None or funding_rate < 0.0:
            reasons.append("short_funding_alignment_failed")
        if oi_change_pct is None or oi_change_pct > -0.5:
            reasons.append("short_oi_alignment_failed")

    return reasons
