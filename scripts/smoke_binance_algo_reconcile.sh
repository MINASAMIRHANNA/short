#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[smoke_binance_algo_reconcile] running dry-run classification/cancel checks"
out="$(docker compose run --rm --no-deps -T nautilus_oms python - <<'PY'
import asyncio
from types import SimpleNamespace

from oms.strategy import PumpOmsStrategy


class FakeRest:
    def __init__(self):
        self.standard_cancel_calls = 0
        self.algo_cancel_calls = 0

    async def open_orders(self, symbol=None):
        return [
            {"symbol": "BTCUSDT", "clientOrderId": "phf-entry-abc", "orderId": 1001, "time": 1},
            {"symbol": "ETHUSDT", "clientOrderId": "other-order", "orderId": 1002, "time": 1},
        ]

    async def open_algo_orders(self, symbol=None):
        return [
            {"symbol": "BTCUSDT", "clientAlgoId": "phf-exit-tr-abc", "algoId": 2001, "time": 1},
        ]

    async def cancel_order(self, symbol, orig_client_order_id=None, order_id=None):
        self.standard_cancel_calls += 1
        return {"ok": False, "status": 400, "error": {"code": -2011, "msg": "Order does not exist."}}

    async def cancel_algo_order(self, algo_id=None, client_algo_id=None):
        self.algo_cancel_calls += 1
        return {"ok": False, "status": 400, "error": {"code": -2011, "msg": "Order does not exist."}}


async def main():
    s = PumpOmsStrategy.__new__(PumpOmsStrategy)
    s.rest = FakeRest()
    s.cfg = SimpleNamespace(oms_ttl_sec=0, exit_repair_min_interval_sec=30)
    s._orphan_cancelled_ids = set()
    s._log = lambda msg: print("LOG", msg)

    std = await s._cancel_standard_order(symbol="BTCUSDT", client_id="phf-entry-abc", order_id=1001)
    algo = await s._cancel_algo_order(symbol="BTCUSDT", client_algo_id="phf-exit-tr-abc", algo_id=2001)
    merged = await s._effective_open_orders()

    assert std["ok"] is True and std["status"] == "ALREADY_GONE", std
    assert algo["ok"] is True and algo["status"] == "ALREADY_GONE", algo
    assert len(merged) == 3, merged

    await s._reconcile_orphan_orders(all_open_orders=merged, position_symbols={"ETHUSDT"})
    # entry + trailing were stale and orphaned -> canceled once each
    assert s.rest.standard_cancel_calls >= 2, s.rest.standard_cancel_calls
    assert s.rest.algo_cancel_calls >= 2, s.rest.algo_cancel_calls

    print("smoke_ok", True)
    print("standard_cancel_calls", s.rest.standard_cancel_calls)
    print("algo_cancel_calls", s.rest.algo_cancel_calls)


asyncio.run(main())
PY
)"
printf '%s\n' "$out"

if ! printf '%s\n' "$out" | grep -q "smoke_ok True"; then
  echo "[smoke_binance_algo_reconcile] FAIL: dry-run checks failed"
  exit 1
fi

echo "[smoke_binance_algo_reconcile] optional live check"
if [ -n "${BINANCE_FUTURES_TESTNET_API_KEY:-}" ] && [ -n "${BINANCE_FUTURES_TESTNET_API_SECRET:-}" ]; then
  docker compose run --rm --no-deps -T nautilus_oms python - <<'PY'
import asyncio
import os
import httpx

from binance_rest import BinanceFuturesREST


async def main():
    client = httpx.AsyncClient(timeout=15.0)
    rest = BinanceFuturesREST(
        client=client,
        key=os.environ.get("BINANCE_FUTURES_TESTNET_API_KEY", ""),
        secret=os.environ.get("BINANCE_FUTURES_TESTNET_API_SECRET", ""),
        base=os.environ.get("FUTURES_REST_BASE", "https://demo-fapi.binance.com"),
    )
    await rest.ping_time_sync()
    orders = await rest.open_algo_orders("BTCUSDT")
    print("live_open_algo_orders_ok", isinstance(orders, (list, dict)))
    await client.aclose()


asyncio.run(main())
PY
else
  echo "[smoke_binance_algo_reconcile] live check skipped (no keys)"
fi

echo "[smoke_binance_algo_reconcile] PASS"
