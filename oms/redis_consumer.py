#!/usr/bin/env python3
from __future__ import annotations

import asyncio
from dataclasses import dataclass

from oms.config import OmsConfig
from redis_queue import RedisQueue


@dataclass
class ConsumeResult:
    payload: str | None


class OmsRedis:
    def __init__(self, cfg: OmsConfig) -> None:
        self.cfg = cfg
        self.queue = RedisQueue(
            redis_url=cfg.redis_url,
            queue_key=cfg.redis_queue_key,
            dlq_key=cfg.redis_dlq_key,
            processed_prefix=cfg.processed_prefix,
        )

    async def connect(self) -> None:
        await self.queue.connect_with_retry()

    async def close(self) -> None:
        await self.queue.close()

    async def consume(self) -> ConsumeResult:
        payload = await self.queue.consume(self.cfg.brpop_timeout_sec)
        return ConsumeResult(payload=payload)

    async def mark_processed_once(self, signal_id: str) -> bool:
        return await self.queue.mark_processed_once(signal_id, self.cfg.idempotency_ttl_sec)

    async def clear_processed(self, signal_id: str) -> None:
        await self.queue.clear_processed(signal_id)

    async def requeue_or_dlq(self, *, signal_id: str, payload: str, reason: str) -> tuple[bool, int]:
        return await self.queue.handle_failure(
            signal_id=signal_id,
            payload=payload,
            reason=reason,
            max_retries=self.cfg.max_retries,
        )

    async def set_json(self, key: str, value: dict, ex: int | None = None) -> None:
        await self.queue.set_json(key, value, ex=ex)

    async def get_json(self, key: str) -> dict | None:
        return await self.queue.get_json(key)

    async def save_armed(self, signal_id: str, data: dict, expires_at_utc_ms: int) -> None:
        await self.queue.save_armed(signal_id, data, expires_at_utc_ms)

    async def remove_armed(self, signal_id: str) -> None:
        await self.queue.remove_armed(signal_id)

    async def due_armed(self, now_utc_ms: int, limit: int = 100) -> list[str]:
        return await self.queue.due_armed(now_utc_ms, limit=limit)

    async def set_symbol_cooldown(self, symbol: str, until_utc_ms: int) -> None:
        await self.queue.set_symbol_cooldown(symbol, until_utc_ms)

    async def get_symbol_cooldown(self, symbol: str) -> int:
        return await self.queue.get_symbol_cooldown(symbol)

    async def increment_daily_trade_count(self, yyyymmdd: str) -> int:
        return await self.queue.increment_daily_trade_count(yyyymmdd)

    async def get_daily_trade_count(self, yyyymmdd: str) -> int:
        return await self.queue.get_daily_trade_count(yyyymmdd)

    async def sleep(self, seconds: float) -> None:
        await asyncio.sleep(seconds)
