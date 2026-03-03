#!/usr/bin/env python3
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from signal_event import SignalEventV1


@dataclass(frozen=True)
class ParsedSignal:
    raw: str
    event: SignalEventV1


def parse_signal(raw: str) -> ParsedSignal:
    event = SignalEventV1.from_json(raw)
    return ParsedSignal(raw=raw, event=event)


def safe_json(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True)


def signal_prefix(signal_id: str, length: int = 18) -> str:
    sid = (signal_id or "").strip().lower()
    if not sid:
        return "missing"
    return sid[:length]
