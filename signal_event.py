#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import time
from typing import Any
from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import field_validator


EventType = Literal["ARM_ENTRY", "CANCEL_ARM", "EXECUTE_MARKET"]
WatchEventType = Literal["ARM_WATCH"]
EntryMode = Literal["STOP_MARKET", "LOCAL_CONFIRM_MARKET"]
Direction = Literal["LONG", "SHORT"]
WorkingType = Literal["MARK_PRICE", "CONTRACT_PRICE"]


class EntrySpec(BaseModel):
    model_config = ConfigDict(extra="ignore")

    mode: EntryMode
    trigger_price: float = Field(gt=0.0)
    max_entry_distance_pct: float = Field(ge=0.0)
    expires_at_utc_ms: int = Field(ge=0)


class ExitsSpec(BaseModel):
    model_config = ConfigDict(extra="ignore")

    sl_pct: float = Field(ge=0.0)
    tp_pct: float = Field(ge=0.0)
    enable_tp: bool = True
    enable_trailing: bool = True
    trail_activate_pct: float = Field(ge=0.0)
    trail_callback_rate: float = Field(ge=0.0)
    working_type: WorkingType = "MARK_PRICE"


class SignalEventV1(BaseModel):
    model_config = ConfigDict(extra="ignore")

    schema_version: Literal["1"] = "1"
    event_type: EventType
    signal_id: str
    ts_utc_ms: int = Field(ge=0)
    source: str = "pump_hunter_futures"
    symbol: str
    direction: Direction
    confidence: float = Field(ge=0.0, le=1.0)
    score: float = Field(ge=0.0, le=1.0)
    notional_usdt: float = Field(gt=0.0)
    leverage: int = Field(ge=1)
    entry: EntrySpec
    exits: ExitsSpec
    filters_snapshot: dict[str, Any] = Field(default_factory=dict)
    meta: dict[str, Any] = Field(default_factory=dict)

    @field_validator("signal_id")
    @classmethod
    def _validate_signal_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("signal_id cannot be empty")
        return value

    @field_validator("symbol")
    @classmethod
    def _validate_symbol(cls, value: str) -> str:
        value = value.strip().upper()
        if not value:
            raise ValueError("symbol cannot be empty")
        return value

    def to_json(self) -> str:
        return self.model_dump_json()

    @classmethod
    def from_json(cls, raw: str) -> "SignalEventV1":
        return cls.model_validate_json(raw)


class ArmWatchEventV1(BaseModel):
    model_config = ConfigDict(extra="ignore")

    schema_version: Literal["1"] = "1"
    event_type: WatchEventType = "ARM_WATCH"
    candidate_id: str
    ts_utc_ms: int = Field(ge=0)
    source: str = "pump_hunter_futures"
    symbol: str
    direction: Direction
    confidence: float = Field(ge=0.0, le=1.0)
    score: float = Field(ge=0.0, le=1.0)
    notional_usdt: float = Field(gt=0.0)
    leverage: int = Field(ge=1)
    entry: EntrySpec
    exits: ExitsSpec
    ttl_sec: int = Field(ge=1)
    trigger_price: float = Field(gt=0.0)
    filters_snapshot: dict[str, Any] = Field(default_factory=dict)
    features: dict[str, Any] = Field(default_factory=dict)
    meta: dict[str, Any] = Field(default_factory=dict)

    @field_validator("candidate_id")
    @classmethod
    def _validate_candidate_id(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("candidate_id cannot be empty")
        return value

    @field_validator("symbol")
    @classmethod
    def _validate_watch_symbol(cls, value: str) -> str:
        value = value.strip().upper()
        if not value:
            raise ValueError("symbol cannot be empty")
        return value

    def to_json(self) -> str:
        return self.model_dump_json()

    @classmethod
    def from_json(cls, raw: str) -> "ArmWatchEventV1":
        return cls.model_validate_json(raw)


def utc_ms() -> int:
    return int(time.time() * 1000)


def deterministic_signal_id(symbol: str, direction: str, arm_ts_ms: int, trigger_price: float) -> str:
    payload = f"{symbol.upper()}|{direction.upper()}|{int(arm_ts_ms)}|{trigger_price:.8f}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_arm_entry_event(
    *,
    symbol: str,
    direction: Direction,
    confidence: float,
    score: float,
    notional_usdt: float,
    leverage: int,
    trigger_price: float,
    max_entry_distance_pct: float,
    expires_at_utc_ms: int,
    sl_pct: float,
    tp_pct: float,
    enable_tp: bool,
    enable_trailing: bool,
    trail_activate_pct: float,
    trail_callback_rate: float,
    working_type: WorkingType,
    filters_snapshot: dict[str, Any] | None = None,
    meta: dict[str, Any] | None = None,
    ts_utc_ms: int | None = None,
    signal_id: str | None = None,
) -> SignalEventV1:
    event_ts = int(ts_utc_ms or utc_ms())
    sid = signal_id or deterministic_signal_id(symbol, direction, event_ts, trigger_price)
    return SignalEventV1(
        schema_version="1",
        event_type="ARM_ENTRY",
        signal_id=sid,
        ts_utc_ms=event_ts,
        source="pump_hunter_futures",
        symbol=symbol,
        direction=direction,
        confidence=float(confidence),
        score=float(score),
        notional_usdt=float(notional_usdt),
        leverage=int(leverage),
        entry=EntrySpec(
            mode="STOP_MARKET",
            trigger_price=float(trigger_price),
            max_entry_distance_pct=float(max_entry_distance_pct),
            expires_at_utc_ms=int(expires_at_utc_ms),
        ),
        exits=ExitsSpec(
            sl_pct=float(sl_pct),
            tp_pct=float(tp_pct),
            enable_tp=bool(enable_tp),
            enable_trailing=bool(enable_trailing),
            trail_activate_pct=float(trail_activate_pct),
            trail_callback_rate=float(trail_callback_rate),
            working_type=working_type,
        ),
        filters_snapshot=filters_snapshot or {},
        meta=meta or {},
    )


def build_arm_watch_event(
    *,
    symbol: str,
    direction: Direction,
    confidence: float,
    score: float,
    notional_usdt: float,
    leverage: int,
    trigger_price: float,
    max_entry_distance_pct: float,
    expires_at_utc_ms: int,
    sl_pct: float,
    tp_pct: float,
    enable_tp: bool,
    enable_trailing: bool,
    trail_activate_pct: float,
    trail_callback_rate: float,
    working_type: WorkingType,
    ttl_sec: int,
    filters_snapshot: dict[str, Any] | None = None,
    features: dict[str, Any] | None = None,
    meta: dict[str, Any] | None = None,
    ts_utc_ms: int | None = None,
    candidate_id: str | None = None,
) -> ArmWatchEventV1:
    event_ts = int(ts_utc_ms or utc_ms())
    cid = candidate_id or deterministic_signal_id(symbol, direction, event_ts, trigger_price)
    return ArmWatchEventV1(
        schema_version="1",
        event_type="ARM_WATCH",
        candidate_id=cid,
        ts_utc_ms=event_ts,
        source="pump_hunter_futures",
        symbol=symbol,
        direction=direction,
        confidence=float(confidence),
        score=float(score),
        notional_usdt=float(notional_usdt),
        leverage=int(leverage),
        entry=EntrySpec(
            mode="STOP_MARKET",
            trigger_price=float(trigger_price),
            max_entry_distance_pct=float(max_entry_distance_pct),
            expires_at_utc_ms=int(expires_at_utc_ms),
        ),
        exits=ExitsSpec(
            sl_pct=float(sl_pct),
            tp_pct=float(tp_pct),
            enable_tp=bool(enable_tp),
            enable_trailing=bool(enable_trailing),
            trail_activate_pct=float(trail_activate_pct),
            trail_callback_rate=float(trail_callback_rate),
            working_type=working_type,
        ),
        ttl_sec=int(ttl_sec),
        trigger_price=float(trigger_price),
        filters_snapshot=filters_snapshot or {},
        features=features or {},
        meta=meta or {},
    )
