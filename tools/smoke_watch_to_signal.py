#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
import uuid


def now_ms() -> int:
    return int(time.time() * 1000)


def build_watch_event(candidate_id: str, score: float) -> str:
    t0 = now_ms()
    payload = {
        "schema_version": "1",
        "event_type": "ARM_WATCH",
        "candidate_id": candidate_id,
        "ts_utc_ms": t0,
        "source": "tools/smoke_watch_to_signal.py",
        "symbol": "BTCUSDT",
        "direction": "LONG",
        "confidence": 0.99,
        "score": score,
        "notional_usdt": 120.0,
        "leverage": 5,
        "entry": {
            "mode": "STOP_MARKET",
            "trigger_price": 50000.0,
            "max_entry_distance_pct": 0.35,
            "expires_at_utc_ms": t0 + 60000,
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
        "trigger_price": 50000.0,
        "filters_snapshot": {
            "funding_ok": True,
            "oi_ok": True,
            "arm_veto_reasons": [],
        },
        "features": {
            "score": score,
            "spread_bps": 0.5,
            "recent_pump_pct": 0.1,
            "entry_distance_pct": 0.05,
            "vol_ratio_watch": 3.0,
            "vol_ratio_entry": 3.0,
            "ret_1m_pct": 0.2,
            "ret_3m_pct": 0.4,
            "ret_5m_pct": 0.5,
            "rsi": 62.0,
            "rsi_slope": 2.0,
            "bb_pct_b": 0.75,
            "price_pos": 0.75,
            "atr_proxy_pct": 0.6,
        },
        "meta": {
            "smoke": True,
            "target_prob": 0.95,
        },
    }
    return json.dumps(payload, separators=(",", ":"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test WATCH -> gatekeeper -> SIGNAL pipeline")
    parser.add_argument("--redis-url", default=os.getenv("REDIS_URL", "redis://localhost:6379/0"))
    parser.add_argument("--watch-key", default=os.getenv("REDIS_WATCH_QUEUE_KEY", "pump_hunter:watch"))
    parser.add_argument("--signals-key", default=os.getenv("REDIS_QUEUE_KEY", "pump_hunter:signals"))
    parser.add_argument("--gk-stats-key", default=os.getenv("GK_STATS_KEY", "pump_hunter:gk_stats"))
    parser.add_argument("--timeout-sec", type=float, default=10.0)
    parser.add_argument("--score", type=float, default=0.95)
    args = parser.parse_args()

    try:
        import redis  # type: ignore
    except Exception as exc:
        print(f"FAIL: missing python package 'redis' ({exc})")
        print("Hint: run inside container or install requirements first.")
        return 2

    client = redis.Redis.from_url(args.redis_url, decode_responses=True)
    candidate_id = f"smoke-watch-to-signal-{uuid.uuid4().hex[:10]}"
    payload = build_watch_event(candidate_id=candidate_id, score=max(0.0, min(1.0, args.score)))

    print(
        f"[smoke_watch_to_signal] push candidate_id={candidate_id} watch_key={args.watch_key} "
        f"signals_key={args.signals_key} timeout={args.timeout_sec:.1f}s"
    )
    client.rpush(args.watch_key, payload)

    deadline = time.time() + max(1.0, args.timeout_sec)
    while time.time() < deadline:
        rows = client.lrange(args.signals_key, 0, 100)
        for row in rows:
            try:
                evt = json.loads(row)
            except Exception:
                continue
            if str(evt.get("signal_id", "")) == candidate_id:
                print("PASS")
                print(json.dumps(evt, indent=2, sort_keys=True))
                return 0
        time.sleep(0.25)

    thresholds = {
        "AI_WATCH_SCORE_MIN": os.getenv("AI_WATCH_SCORE_MIN", "<unset>"),
        "AI_MIN_PUMP_PROB_ARM": os.getenv("AI_MIN_PUMP_PROB_ARM", "<unset>"),
        "GK_WATCH_SCORE_THRESHOLD": os.getenv("GK_WATCH_SCORE_THRESHOLD", "<unset>"),
        "GK_PROB_THRESHOLD": os.getenv("GK_PROB_THRESHOLD", "<unset>"),
        "GK_DEBUG_FORCE_ARM_ABOVE_PROB": os.getenv("GK_DEBUG_FORCE_ARM_ABOVE_PROB", "<unset>"),
        "OI_ENFORCE_STAGE": os.getenv("OI_ENFORCE_STAGE", "<unset>"),
        "REQUIRE_OI_ON_ARM": os.getenv("REQUIRE_OI_ON_ARM", "<unset>"),
        "ALLOW_OI_UNKNOWN_ON_ARM": os.getenv("ALLOW_OI_UNKNOWN_ON_ARM", "<unset>"),
    }
    gk_stats_raw = client.get(args.gk_stats_key)
    gk_stats = None
    if gk_stats_raw:
        try:
            gk_stats = json.loads(gk_stats_raw)
        except Exception:
            gk_stats = gk_stats_raw

    print("FAIL")
    print(f"candidate_id={candidate_id}")
    print(f"thresholds={json.dumps(thresholds, sort_keys=True)}")
    print(f"gk_stats_key={args.gk_stats_key} gk_stats={json.dumps(gk_stats, sort_keys=True) if isinstance(gk_stats, dict) else gk_stats}")
    print(f"watch_len={client.llen(args.watch_key)} signals_len={client.llen(args.signals_key)}")
    print(
        "hint: run with relaxed gating for pipeline proof "
        "(AI_MIN_PUMP_PROB_ARM=0.50 OI_ENFORCE_STAGE=off REQUIRE_OI_ON_ARM=false)"
    )
    for cmd in (
        ["docker", "compose", "logs", "--tail", "50", "ai_gatekeeper"],
        ["docker", "logs", "--tail", "50", "ai_gatekeeper"],
    ):
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=8.0, check=False)
        except Exception:
            continue
        out = (proc.stdout or "") + (proc.stderr or "")
        if out.strip():
            print("last_gk_logs:")
            print(out[-12000:])
            break
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
