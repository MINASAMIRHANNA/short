#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config import load_producer_config
from pump_hunter_futures_ws import Candle
from pump_hunter_futures_ws import Ring
from pump_hunter_futures_ws import compute_features
from pump_hunter_futures_ws import evaluate_pump_exhaustion_short_setup
from quality import calc_recent_pump_pct


def _build_synthetic_ring() -> Ring:
    ring = Ring(maxlen=200)
    base = 100.0
    now_ms = int(time.time() * 1000)
    for i in range(80):
        # Build a strong 5m up move into an exhaustion candle with upper wick + weak close.
        if i < 70:
            close = base * (1.0 + (i / 70.0) * 0.04)
        elif i < 75:
            close = base * 1.055
        elif i == 79:
            close = base * 1.045
        else:
            close = base * 1.060

        prev_close = ring.d[-1].close if len(ring.d) > 0 else base
        open_px = prev_close
        high = max(open_px, close) * (1.0 + (0.02 if i == 79 else 0.005))
        low = min(open_px, close) * 0.998
        vol = 1000.0 + (200.0 if i >= 75 else 0.0)
        ring.append(
            Candle(
                open_time=now_ms + i * 60_000,
                open=open_px,
                high=high,
                low=low,
                close=close,
                volume=vol,
                close_time=now_ms + (i + 1) * 60_000,
            )
        )
    return ring


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke-check pump exhaustion short evaluator")
    parser.add_argument("--change24h", type=float, default=9.0, help="Synthetic 24h change percent")
    args = parser.parse_args()

    cfg = load_producer_config()
    ring = _build_synthetic_ring()
    feats = compute_features(ring)
    if not feats:
        print("FAIL: features_not_ready")
        return 1

    _, high, low, _, _ = ring.as_lists()
    pump_exh_pct = calc_recent_pump_pct(high, low, cfg.exh_pump_lookback)
    ok, reason = evaluate_pump_exhaustion_short_setup(
        feats=feats,
        pump_exh_pct=pump_exh_pct,
        change24h_pct=args.change24h,
        cfg=cfg,
    )

    payload = {
        "setup_mode": cfg.setup_mode,
        "short_only": cfg.short_only,
        "change24h_pct": args.change24h,
        "pump_exh_pct": pump_exh_pct,
        "ok": ok,
        "reason": reason,
        "feats": {
            "ret_1_pct": feats.get("ret_1_pct"),
            "ret_5_pct": feats.get("ret_5_pct"),
            "rsi_14": feats.get("rsi_14"),
            "rsi_slope": feats.get("rsi_slope"),
            "bb_pct_b": feats.get("bb_pct_b"),
            "price_position": feats.get("price_position"),
            "upper_wick_ratio": feats.get("upper_wick_ratio"),
            "close_pos": feats.get("close_pos"),
            "volume_ratio": feats.get("volume_ratio"),
        },
    }
    print(json.dumps(payload, sort_keys=True))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
