#!/usr/bin/env python3
from __future__ import annotations

import json
import time
from typing import Any

import redis.asyncio as redis


class RedisQueue:
    def __init__(
        self,
        *,
        redis_url: str,
        queue_key: str,
        dlq_key: str = "pump_hunter:dead_letters",
        processed_prefix: str = "processed:",
    ) -> None:
        self.redis_url = redis_url
        self.queue_key = queue_key
        self.dlq_key = dlq_key
        self.processed_prefix = processed_prefix
        self.client = redis.from_url(redis_url, decode_responses=True)

    async def connect_with_retry(self) -> None:
        backoff = 1.0
        while True:
            try:
                await self.client.ping()
                print(f"[redis] connected url={self.redis_url}", flush=True)
                return
            except Exception as exc:
                print(f"[redis] connect error={exc} retry_in={backoff:.1f}s", flush=True)
                await self.sleep(backoff)
                backoff = min(30.0, backoff * 1.7)

    async def close(self) -> None:
        await self.client.aclose()

    async def publish(self, payload: str) -> None:
        await self.client.rpush(self.queue_key, payload)

    async def consume(self, timeout_sec: int) -> str | None:
        item = await self.client.brpop(self.queue_key, timeout=timeout_sec)
        if item is None:
            return None
        _, payload = item
        return payload

    async def mark_processed_once(self, signal_id: str, ttl_sec: int) -> bool:
        key = f"{self.processed_prefix}{signal_id}"
        inserted = await self.client.set(key, str(int(time.time())), nx=True, ex=ttl_sec)
        return bool(inserted)

    async def clear_processed(self, signal_id: str) -> None:
        key = f"{self.processed_prefix}{signal_id}"
        await self.client.delete(key)

    async def handle_failure(
        self,
        *,
        signal_id: str,
        payload: str,
        reason: str,
        max_retries: int,
        attempts_ttl_sec: int = 86_400,
    ) -> tuple[bool, int]:
        attempts_key = f"retry:{signal_id}"
        attempts = int(await self.client.incr(attempts_key))
        await self.client.expire(attempts_key, attempts_ttl_sec)

        if attempts <= max_retries:
            await self.client.rpush(self.queue_key, payload)
            return True, attempts

        dlq_entry = json.dumps(
            {
                "ts_utc_ms": int(time.time() * 1000),
                "signal_id": signal_id,
                "reason": reason,
                "attempts": attempts,
                "payload": payload,
            },
            separators=(",", ":"),
        )
        await self.client.rpush(self.dlq_key, dlq_entry)
        await self.client.delete(attempts_key)
        return False, attempts

    async def set_json(self, key: str, value: dict[str, Any], ex: int | None = None) -> None:
        raw = json.dumps(value, separators=(",", ":"))
        if ex is None:
            await self.client.set(key, raw)
        else:
            await self.client.set(key, raw, ex=ex)

    async def get_json(self, key: str) -> dict[str, Any] | None:
        raw = await self.client.get(key)
        if not raw:
            return None
        try:
            return json.loads(raw)
        except Exception:
            return None

    async def delete(self, key: str) -> None:
        await self.client.delete(key)

    async def set_symbol_cooldown(self, symbol: str, until_utc_ms: int) -> None:
        key = f"cooldown:{symbol.upper()}"
        ttl = max(1, int((until_utc_ms - int(time.time() * 1000)) / 1000))
        await self.client.set(key, str(until_utc_ms), ex=ttl)

    async def get_symbol_cooldown(self, symbol: str) -> int:
        raw = await self.client.get(f"cooldown:{symbol.upper()}")
        if not raw:
            return 0
        try:
            return int(raw)
        except Exception:
            return 0

    async def increment_daily_trade_count(self, yyyymmdd: str) -> int:
        key = f"trades:{yyyymmdd}"
        count = int(await self.client.incr(key))
        await self.client.expire(key, 172_800)
        return count

    async def get_daily_trade_count(self, yyyymmdd: str) -> int:
        raw = await self.client.get(f"trades:{yyyymmdd}")
        if not raw:
            return 0
        try:
            return int(raw)
        except Exception:
            return 0

    async def save_armed(self, signal_id: str, data: dict[str, Any], expires_at_utc_ms: int) -> None:
        key = f"armed:{signal_id}"
        await self.set_json(key, data, ex=max(10, int((expires_at_utc_ms - int(time.time() * 1000)) / 1000) + 120))
        await self.client.zadd("armed:index", {signal_id: expires_at_utc_ms})

    async def due_armed(self, now_utc_ms: int, limit: int = 100) -> list[str]:
        items = await self.client.zrangebyscore("armed:index", min="-inf", max=now_utc_ms, start=0, num=limit)
        return [str(x) for x in items]

    async def all_armed(self, limit: int = 500) -> list[str]:
        items = await self.client.zrange("armed:index", 0, max(0, limit - 1))
        return [str(x) for x in items]

    async def remove_armed(self, signal_id: str) -> None:
        await self.client.zrem("armed:index", signal_id)
        await self.client.delete(f"armed:{signal_id}")

    async def sleep(self, seconds: float) -> None:
        import asyncio

        await asyncio.sleep(seconds)
