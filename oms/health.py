#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass


@dataclass
class HealthState:
    started_utc_ms: int
    last_signal_utc_ms: int = 0
    last_watchdog_utc_ms: int = 0
    last_error: str = ""
    last_reconcile_utc_ms: int = 0
    open_positions_count: int = 0
    open_orders_count: int = 0
    exits_missing_detected: int = 0
    exits_repaired: int = 0
    stale_arms_canceled: int = 0

    def mark_signal(self) -> None:
        self.last_signal_utc_ms = int(time.time() * 1000)

    def mark_watchdog(self) -> None:
        self.last_watchdog_utc_ms = int(time.time() * 1000)

    def mark_reconcile(self) -> None:
        self.last_reconcile_utc_ms = int(time.time() * 1000)

    def update_reconcile_stats(
        self,
        *,
        open_positions_count: int,
        open_orders_count: int,
        exits_missing_detected: int,
        exits_repaired: int,
        stale_arms_canceled: int,
    ) -> None:
        self.open_positions_count = max(0, int(open_positions_count))
        self.open_orders_count = max(0, int(open_orders_count))
        self.exits_missing_detected = max(0, int(exits_missing_detected))
        self.exits_repaired = max(0, int(exits_repaired))
        self.stale_arms_canceled = max(0, int(stale_arms_canceled))
        self.mark_reconcile()

    def mark_error(self, err: str) -> None:
        self.last_error = str(err)[:1000]

    def snapshot(self) -> dict[str, object]:
        now = int(time.time() * 1000)
        return {
            "status": "ok",
            "ts_utc_ms": now,
            "started_utc_ms": self.started_utc_ms,
            "uptime_sec": max(0, int((now - self.started_utc_ms) / 1000)),
            "last_signal_utc_ms": self.last_signal_utc_ms,
            "last_watchdog_utc_ms": self.last_watchdog_utc_ms,
            "last_reconcile_utc_ms": self.last_reconcile_utc_ms,
            "open_positions_count": self.open_positions_count,
            "open_orders_count": self.open_orders_count,
            "exits_missing_detected": self.exits_missing_detected,
            "exits_repaired": self.exits_repaired,
            "stale_arms_canceled": self.stale_arms_canceled,
            "last_error": self.last_error,
        }


class HealthServer:
    def __init__(self, state: HealthState, host: str, port: int) -> None:
        self.state = state
        self.host = host
        self.port = port
        self._server: asyncio.AbstractServer | None = None

    async def _handler(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            req_line = await reader.readline()
            path = "/"
            if req_line:
                parts = req_line.decode("utf-8", errors="ignore").strip().split(" ")
                if len(parts) >= 2:
                    path = parts[1]

            # Drain headers
            while True:
                line = await reader.readline()
                if not line or line in (b"\r\n", b"\n"):
                    break

            if path not in {"/health", "/ready", "/"}:
                body = b"not found"
                writer.write(b"HTTP/1.1 404 Not Found\r\n")
                writer.write(b"Content-Type: text/plain\r\n")
                writer.write(f"Content-Length: {len(body)}\r\n\r\n".encode("utf-8"))
                writer.write(body)
                await writer.drain()
                writer.close()
                await writer.wait_closed()
                return

            payload = json.dumps(self.state.snapshot(), separators=(",", ":")).encode("utf-8")
            writer.write(b"HTTP/1.1 200 OK\r\n")
            writer.write(b"Content-Type: application/json\r\n")
            writer.write(f"Content-Length: {len(payload)}\r\n\r\n".encode("utf-8"))
            writer.write(payload)
            await writer.drain()
        except Exception:
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handler, host=self.host, port=self.port)
        print(f"[OMS] health endpoint listening host={self.host} port={self.port}", flush=True)

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
