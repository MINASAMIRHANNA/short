#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[smoke_oms_exit_idempotency] ensuring services"
docker compose up -d redis

echo "[smoke_oms_exit_idempotency] running idempotency scenario"
out="$(docker compose run --rm --no-deps -T nautilus_oms env DRY_RUN=0 python - <<'PY'
import asyncio
import time
from dataclasses import replace

from oms.config import load_oms_config
from oms.health import HealthState
from oms.redis_consumer import OmsRedis
from oms.strategy import PumpOmsStrategy
from signal_event import build_arm_entry_event


class DummyRest:
    key = "k"
    secret = "s"

    async def open_orders(self, symbol=None):
        return []

    async def ticker_price(self, symbol):
        return 100.0


def build_strategy(cfg, redis):
    s = PumpOmsStrategy.__new__(PumpOmsStrategy)
    s.cfg = cfg
    s.redis = redis
    s.rest = DummyRest()
    s.health = HealthState(started_utc_ms=int(time.time() * 1000))
    s._local_order_map = {}
    s._entry_submitted = set()
    s._exit_submitted = set()
    s._cancel_unknown_seen = set()
    s._probe_unavailable_logged = False
    s._symbol_filters = {}
    s._exchange_info_refresh_ms = 0
    s._tasks = set()
    s._running = False
    logs = []
    s._log = lambda msg: logs.append(msg)
    s._audit = lambda row: None

    async def _pos_amt(symbol):
        return 1.0

    s._symbol_position_amt = _pos_amt
    s._entry_based_exit_prices = lambda **kwargs: ("99.0", "101.0")
    s._mk_qty = lambda value: value
    s._mk_price = lambda value: value
    s._mk_client_id = lambda value: value
    s._trigger_type = lambda working_type: working_type
    s._order_factory_call = lambda kind, **kwargs: {"kind": kind, "kwargs": kwargs}

    def submit_order(order):
        cid = str(order.get("kwargs", {}).get("client_order_id", ""))
        raise RuntimeError(f"Order denied: duplicate ClientOrderId('{cid}')")

    s.submit_order = submit_order
    return s, logs


async def main():
    cfg = replace(load_oms_config(), dry_run=False)
    redis = OmsRedis(cfg)
    await redis.connect()

    signal_id = "smoke-exit-idempotency-001"
    event = build_arm_entry_event(
        symbol="BTCUSDT",
        direction="LONG",
        confidence=0.9,
        score=0.9,
        notional_usdt=120.0,
        leverage=5,
        trigger_price=100.0,
        max_entry_distance_pct=0.35,
        expires_at_utc_ms=int(time.time() * 1000) + 60000,
        sl_pct=1.0,
        tp_pct=2.0,
        enable_tp=False,
        enable_trailing=True,
        trail_activate_pct=0.8,
        trail_callback_rate=0.8,
        working_type="MARK_PRICE",
        signal_id=signal_id,
    )
    state = {
        "signal_id": signal_id,
        "symbol": "BTCUSDT",
        "entry_fill_price": 100.0,
        "sl_client_id": "phf-exit-sl-smokeexitid",
        "tr_client_id": "phf-exit-tr-smokeexitid",
        "tp_client_id": "",
        "plan": {"tick_size": "0.1", "qty_step": "0.001"},
        "event": event.model_dump(mode="json"),
    }
    await redis.queue.client.delete(f"phf:exit_state:{signal_id}")
    await redis.queue.client.delete(f"oms:state:{signal_id}")
    await redis.set_json(f"oms:state:{signal_id}", state, ex=3600)

    s1, logs1 = build_strategy(cfg, redis)
    r1 = await s1._attach_exits_for_signal(signal_id, state, repair_mode=True)
    r2 = await s1._attach_exits_for_signal(signal_id, state, repair_mode=True)

    # Simulate restart: new strategy object with empty in-memory submitted set.
    s2, logs2 = build_strategy(cfg, redis)
    r3 = await s2._attach_exits_for_signal(signal_id, state, repair_mode=True)

    exit_state = await redis.get_json(f"phf:exit_state:{signal_id}") or {}
    await redis.close()

    assert int(r2.get("missing", -1)) == 0 and int(r2.get("repaired", -1)) == 0, f"second pass not idempotent: {r2}"
    assert int(r3.get("missing", -1)) == 0 and int(r3.get("repaired", -1)) == 0, f"restart pass not idempotent: {r3}"
    assert str(exit_state.get("sl_status", "")).lower() == "assumed_existing", f"bad sl_status: {exit_state}"
    assert str(exit_state.get("tr_status", "")).lower() == "assumed_existing", f"bad tr_status: {exit_state}"

    print("scenario_ok", True)
    print("first_call", r1)
    print("second_call", r2)
    print("after_restart_call", r3)
    print("duplicate_logs_first", len([x for x in logs1 if "duplicate assumed existing" in x]))
    print("duplicate_logs_restart", len([x for x in logs2 if "duplicate assumed existing" in x]))
    print("exit_state", {
        "sl_status": exit_state.get("sl_status"),
        "tr_status": exit_state.get("tr_status"),
        "attempts": exit_state.get("attempts"),
    })


asyncio.run(main())
PY
)"
printf '%s\n' "$out"

if ! printf '%s\n' "$out" | grep -q "scenario_ok True"; then
  echo "[smoke_oms_exit_idempotency] FAIL: scenario did not pass"
  exit 1
fi

echo "[smoke_oms_exit_idempotency] PASS"
