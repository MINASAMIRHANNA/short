#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from signal_event import build_arm_entry_event


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Publish a test ARM_ENTRY event to Redis")
    p.add_argument("--symbol", default="BTCUSDT")
    p.add_argument("--direction", choices=["LONG", "SHORT"], default="LONG")
    p.add_argument("--notional-usdt", type=float, default=120.0)
    p.add_argument("--trigger-price", type=float, default=50000.0)
    p.add_argument("--expires-sec", type=int, default=60)
    p.add_argument("--score", type=float, default=0.85)
    p.add_argument("--confidence", type=float, default=0.85)
    p.add_argument("--duplicate", action="store_true", help="publish the exact same signal twice")
    return p.parse_args()


async def main() -> None:
    args = parse_args()
    from redis_queue import RedisQueue
    redis_url = os.getenv("REDIS_URL", "redis://redis:6379/0").strip()
    queue_key = os.getenv("REDIS_QUEUE_KEY", "pump_hunter:signals").strip()

    queue = RedisQueue(redis_url=redis_url, queue_key=queue_key)
    await queue.connect_with_retry()

    event = build_arm_entry_event(
        symbol=args.symbol,
        direction=args.direction,  # type: ignore[arg-type]
        confidence=args.confidence,
        score=args.score,
        notional_usdt=args.notional_usdt,
        leverage=int(os.getenv("PUMP_LEVERAGE", "5")),
        trigger_price=args.trigger_price,
        max_entry_distance_pct=float(os.getenv("MAX_ENTRY_DISTANCE_PCT", "0.35")),
        expires_at_utc_ms=int(time.time() * 1000) + args.expires_sec * 1000,
        sl_pct=float(os.getenv("PUMP_SL_PCT", "1.0")),
        tp_pct=float(os.getenv("PUMP_TP_PCT", "2.0")),
        enable_tp=True,
        enable_trailing=True,
        trail_activate_pct=float(os.getenv("PUMP_TRAIL_ACTIVATE_PCT", "0.8")),
        trail_callback_rate=float(os.getenv("PUMP_TRAIL_CALLBACK_RATE", "0.8")),
        working_type=os.getenv("PUMP_WORKING_TYPE", "MARK_PRICE").strip().upper(),  # type: ignore[arg-type]
        filters_snapshot={
            "funding": 0.0001,
            "oi_change_pct": 2.0,
            "spread_bps": 2.1,
            "quote_volume_24h": 50_000_000,
            "recent_pump_pct": 0.3,
        },
        meta={"tool": "tools/publish_test_signal.py", "rand": random.random()},
    )

    payload = event.to_json()
    await queue.publish(payload)
    if args.duplicate:
        await queue.publish(payload)

    await queue.close()
    print(
        f"published signal_id={event.signal_id} event_type={event.event_type} symbol={event.symbol} "
        f"direction={event.direction} duplicate={args.duplicate} queue={queue_key}",
        flush=True,
    )


if __name__ == "__main__":
    asyncio.run(main())
