#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import time
import uuid


def _now_ms() -> int:
    return int(time.time() * 1000)


def build_watch_payload(candidate_id: str) -> str:
    now_ms = _now_ms()
    expires_ms = now_ms + 60_000
    payload = {
        "schema_version": "1",
        "event_type": "ARM_WATCH",
        "candidate_id": candidate_id,
        "ts_utc_ms": now_ms,
        "source": "tools/smoke_watch_publish.py",
        "symbol": "BTCUSDT",
        "direction": "LONG",
        "confidence": 0.99,
        "score": 0.99,
        "notional_usdt": 120.0,
        "leverage": 5,
        "entry": {
            "mode": "STOP_MARKET",
            "trigger_price": 50_000.0,
            "max_entry_distance_pct": 0.35,
            "expires_at_utc_ms": expires_ms,
        },
        "exits": {
            "sl_pct": 1.0,
            "tp_pct": 2.0,
            "enable_tp": True,
            "enable_trailing": False,
            "trail_activate_pct": 0.8,
            "trail_callback_rate": 0.8,
            "working_type": "MARK_PRICE",
        },
        "ttl_sec": 60,
        "trigger_price": 50_000.0,
        "filters_snapshot": {
            "funding_ok": True,
            "oi_ok": True,
            "arm_veto_reasons": [],
        },
        "features": {
            "score": 0.99,
            "spread_bps": 1.0,
            "recent_pump_pct": 0.2,
            "entry_distance_pct": 0.1,
            "vol_ratio_watch": 2.5,
            "ret_1m_pct": 0.2,
            "rsi": 60.0,
            "bb_pct_b": 0.7,
            "price_pos": 0.7,
            "atr_proxy_pct": 0.5,
        },
        "meta": {
            "smoke": True,
        },
    }
    return json.dumps(payload, separators=(",", ":"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test WATCH -> Gatekeeper -> SIGNAL pipeline")
    parser.add_argument("--redis-url", default=os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    parser.add_argument("--watch-key", default=os.getenv("REDIS_WATCH_QUEUE_KEY", "pump_hunter:watch"))
    parser.add_argument("--signals-key", default=os.getenv("REDIS_QUEUE_KEY", "pump_hunter:signals"))
    parser.add_argument("--timeout-sec", type=float, default=10.0)
    args = parser.parse_args()

    try:
        import redis  # type: ignore
    except Exception as exc:
        print(f"FAIL: missing python package 'redis' ({exc})")
        print("Hint: run inside container or install requirements first.")
        return 2

    client = redis.Redis.from_url(args.redis_url, decode_responses=True)
    candidate_id = f"smoke-watch-{uuid.uuid4().hex[:10]}"
    watch_payload = build_watch_payload(candidate_id)

    print(
        f"[smoke_watch_publish] push watch candidate_id={candidate_id} redis={args.redis_url} "
        f"watch_key={args.watch_key} signals_key={args.signals_key}"
    )
    client.rpush(args.watch_key, watch_payload)

    deadline = time.time() + max(1.0, args.timeout_sec)
    while time.time() < deadline:
        raw_items = client.lrange(args.signals_key, 0, 50)
        for raw in raw_items:
            try:
                event = json.loads(raw)
            except Exception:
                continue
            if str(event.get("signal_id", "")) == candidate_id:
                print("PASS")
                print(json.dumps(event, indent=2, sort_keys=True))
                return 0
        time.sleep(0.25)

    signals_len = int(client.llen(args.signals_key) or 0)
    print(
        f"FAIL: no signal found for candidate_id={candidate_id} within {args.timeout_sec:.1f}s "
        f"signals_len={signals_len}"
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
