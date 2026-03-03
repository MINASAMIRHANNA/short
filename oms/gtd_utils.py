#!/usr/bin/env python3
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from datetime import timedelta
from datetime import timezone


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def ceil_to_next_second(dt: datetime) -> datetime:
    dt_utc = _as_utc(dt)
    if dt_utc.microsecond == 0:
        return dt_utc
    return dt_utc.replace(microsecond=0) + timedelta(seconds=1)


@dataclass(frozen=True)
class GTDExpiryPlan:
    now_utc: datetime
    desired_expiry_utc: datetime
    min_required_expiry_utc: datetime
    effective_expiry_utc: datetime
    delta_sec: float
    clamped_by_min_window: bool


def compute_gtd_expiry_plan(
    *,
    now_utc: datetime,
    ttl_sec: int,
    gtd_min_ahead_sec: int,
    desired_expiry_utc: datetime | None = None,
) -> GTDExpiryPlan:
    now_dt = _as_utc(now_utc)
    min_ahead_sec = max(int(gtd_min_ahead_sec), 605)
    ttl = max(1, int(ttl_sec))

    desired = desired_expiry_utc or (now_dt + timedelta(seconds=ttl))
    desired = ceil_to_next_second(_as_utc(desired))
    min_required = ceil_to_next_second(now_dt) + timedelta(seconds=min_ahead_sec)

    effective = desired if desired >= min_required else min_required
    clamped = effective != desired
    delta_sec = (effective - now_dt).total_seconds()

    if delta_sec < 600.0:
        effective = min_required
        clamped = True
        delta_sec = (effective - now_dt).total_seconds()

    return GTDExpiryPlan(
        now_utc=now_dt,
        desired_expiry_utc=desired,
        min_required_expiry_utc=min_required,
        effective_expiry_utc=effective,
        delta_sec=delta_sec,
        clamped_by_min_window=clamped,
    )
