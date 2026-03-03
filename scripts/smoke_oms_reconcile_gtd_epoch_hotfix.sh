#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[smoke_oms_reconcile_gtd_epoch_hotfix] compile"
python3 -m compileall .

echo "[smoke_oms_reconcile_gtd_epoch_hotfix] ensuring redis"
docker compose up -d redis >/dev/null

echo "[smoke_oms_reconcile_gtd_epoch_hotfix] validating GTD sanitizer + idempotent -2011 cancel"
out="$(docker compose run --rm --no-deps -T nautilus_oms python - <<'PY'
import asyncio
from types import SimpleNamespace

from oms.nautilus_runtime_patch import _safe_reconcile_call
from oms.nautilus_runtime_patch import _sanitize_gtd_report
from oms.nautilus_runtime_patch import apply_runtime_patches
from oms.strategy import PumpOmsStrategy
from nautilus_trader.model.enums import TimeInForce


class FakeLogger:
    def warning(self, msg):
        print('LOG', msg)

    def error(self, msg):
        print('LOG', msg)


class FakeReport:
    def __init__(self):
        self.client_order_id = 'phf-gtd-bad'
        self.instrument_id = 'BTCUSDT-PERP.BINANCE'
        self.time_in_force = TimeInForce.GTD
        self.expire_time = None


def fake_reconcile(_engine, report):
    if report.time_in_force == TimeInForce.GTD:
        raise ValueError('`expire_time_ns` cannot be <= UNIX epoch.')
    return True


async def test_cancel_idempotent():
    class FakeRest:
        async def cancel_order(self, symbol, orig_client_order_id=None, order_id=None):
            return {'ok': False, 'status': 400, 'error': {'code': -2011, 'msg': 'Order does not exist.'}}

        async def cancel_algo_order(self, algo_id=None, client_algo_id=None):
            return {'ok': False, 'status': 400, 'error': {'code': -2011, 'msg': 'Order does not exist.'}}

    s = PumpOmsStrategy.__new__(PumpOmsStrategy)
    s.rest = FakeRest()
    s._log = lambda msg: print('LOG', msg)

    out1 = await s._cancel_standard_order(symbol='BTCUSDT', client_id='phf-test', order_id=1)
    out2 = await s._cancel_algo_order(symbol='BTCUSDT', client_algo_id='phf-test-algo', algo_id=2)

    assert out1.get('ok') is True and out1.get('status') == 'ALREADY_GONE', out1
    assert out2.get('ok') is True and out2.get('status') == 'ALREADY_GONE', out2


apply_runtime_patches()
logger = FakeLogger()
report = FakeReport()
_sanitize_gtd_report(report, logger=logger, source='smoke')
assert report.time_in_force == TimeInForce.GTC, report.time_in_force

ok = _safe_reconcile_call(fake_reconcile, SimpleNamespace(_log=logger), FakeReport(), logger=logger)
assert ok is True, ok

asyncio.run(test_cancel_idempotent())
print('gtd_guard_ok', True)
print('cancel_idempotent_ok', True)
PY
)"
printf '%s\n' "$out"

if ! printf '%s\n' "$out" | grep -q "gtd_guard_ok True"; then
  echo "[smoke_oms_reconcile_gtd_epoch_hotfix] FAIL: GTD guard check failed"
  exit 1
fi
if ! printf '%s\n' "$out" | grep -q "cancel_idempotent_ok True"; then
  echo "[smoke_oms_reconcile_gtd_epoch_hotfix] FAIL: -2011 idempotent cancel check failed"
  exit 1
fi

echo "[smoke_oms_reconcile_gtd_epoch_hotfix] PASS"
