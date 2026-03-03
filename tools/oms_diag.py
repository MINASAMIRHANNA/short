#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from typing import Any

import httpx

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from binance_rest import BinanceFuturesREST
from oms.config import load_oms_config
from oms.config import resolve_live_credentials
from redis_queue import RedisQueue


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Pump OMS diagnostics")
    p.add_argument("--symbol", default="BTCUSDT", help="Symbol for open order check")
    p.add_argument("--force-reconcile", action="store_true", help="Set redis flag for immediate OMS reconcile")
    p.add_argument("--json", action="store_true", help="JSON output")
    return p.parse_args()


async def main() -> None:
    args = parse_args()
    cfg = load_oms_config()

    report: dict[str, Any] = {
        "mode": cfg.oms_mode,
        "redis_url": cfg.redis_url,
        "queue": cfg.redis_queue_key,
        "symbol": args.symbol.upper(),
        "futures_testnet": cfg.futures_testnet,
        "dry_run": cfg.dry_run,
    }

    queue = RedisQueue(redis_url=cfg.redis_url, queue_key=cfg.redis_queue_key, dlq_key=cfg.redis_dlq_key)
    redis_connected = False
    try:
        await asyncio.wait_for(queue.connect_with_retry(), timeout=6.0)
        redis_connected = True
    except Exception as exc:
        report["redis_error"] = f"connect_timeout_or_error:{exc}"

    ping = False
    if redis_connected:
        try:
            ping = await queue.client.ping()
        except Exception as exc:
            report["redis_error"] = str(exc)
    report["redis_ping"] = bool(ping)

    if args.force_reconcile and redis_connected:
        await queue.set_json("oms:force_reconcile", {"ts_utc_ms": int(time.time() * 1000), "source": "oms_diag"}, ex=120)
        report["force_reconcile"] = "requested"
    elif args.force_reconcile:
        report["force_reconcile"] = "skipped_no_redis"

    api_key, api_secret = resolve_live_credentials(cfg)
    http_client = httpx.AsyncClient(timeout=15.0)
    rest = BinanceFuturesREST(client=http_client, key=api_key, secret=api_secret, base=cfg.rest_base, timeout=15.0)

    try:
        await rest.ping_time_sync()
        report["binance_time_sync"] = True
    except Exception as exc:
        report["binance_time_sync"] = False
        report["binance_sync_error"] = str(exc)

    if api_key and api_secret:
        try:
            positions = await rest.position_risk()
            if isinstance(positions, dict) and positions.get("ok") is False:
                report["positions_error"] = positions
            else:
                open_positions = []
                for row in positions:
                    try:
                        amt = float(row.get("positionAmt", "0") or 0)
                    except Exception:
                        amt = 0.0
                    if abs(amt) <= 1e-12:
                        continue
                    open_positions.append(
                        {
                            "symbol": row.get("symbol"),
                            "positionAmt": row.get("positionAmt"),
                            "entryPrice": row.get("entryPrice"),
                            "markPrice": row.get("markPrice"),
                            "unRealizedProfit": row.get("unRealizedProfit"),
                        }
                    )
                report["open_positions"] = open_positions
        except Exception as exc:
            report["positions_error"] = str(exc)

        try:
            orders = await rest.open_orders(args.symbol.upper())
            if isinstance(orders, dict) and orders.get("ok") is False:
                report["open_orders_error"] = orders
            else:
                report["open_orders"] = [
                    {
                        "symbol": row.get("symbol"),
                        "status": row.get("status"),
                        "type": row.get("type"),
                        "side": row.get("side"),
                        "clientOrderId": row.get("clientOrderId"),
                        "origQty": row.get("origQty"),
                        "stopPrice": row.get("stopPrice"),
                        "price": row.get("price"),
                    }
                    for row in orders
                ]
        except Exception as exc:
            report["open_orders_error"] = str(exc)
    else:
        report["credentials"] = "missing_api_key_or_secret"

    if redis_connected:
        last_reconcile = await queue.get_json("oms:last_reconcile")
        if last_reconcile:
            report["last_reconcile"] = last_reconcile

    await http_client.aclose()
    if redis_connected:
        await queue.close()

    if args.json:
        print(json.dumps(report, separators=(",", ":"), ensure_ascii=True))
        return

    print("=== OMS Diagnostics ===")
    print(f"mode={report['mode']} dry_run={report['dry_run']} testnet={report['futures_testnet']}")
    print(f"redis_ping={report.get('redis_ping')}")
    if report.get("force_reconcile"):
        print("force_reconcile=requested")

    if "open_positions" in report:
        print(f"open_positions={len(report['open_positions'])}")
        for row in report["open_positions"]:
            print(f"  {row['symbol']} amt={row['positionAmt']} entry={row['entryPrice']} mark={row['markPrice']}")

    if "open_orders" in report:
        print(f"open_orders[{args.symbol.upper()}]={len(report['open_orders'])}")
        for row in report["open_orders"]:
            print(
                f"  {row['clientOrderId']} type={row['type']} side={row['side']} "
                f"status={row['status']} stop={row['stopPrice']} qty={row['origQty']}"
            )

    if "last_reconcile" in report:
        print(f"last_reconcile={report['last_reconcile']}")


if __name__ == "__main__":
    asyncio.run(main())
