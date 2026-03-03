#!/usr/bin/env python3
from __future__ import annotations

import inspect
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from oms.config import sanitize_strategy_id


def _as_name_str(value):
    if isinstance(value, str):
        return value
    raw_value = getattr(value, "value", None)
    if isinstance(raw_value, str):
        return raw_value
    to_str = getattr(value, "to_str", None)
    if callable(to_str):
        try:
            s = to_str()
            if isinstance(s, str):
                return s
        except Exception:
            pass
    return str(value)


def main() -> int:
    try:
        from nautilus_trader.config import StrategyConfig
        from nautilus_trader.model.identifiers import StrategyId
    except Exception as exc:
        print(f"smoke skip: nautilus_trader import failed err={exc}")
        return 1

    strategy_id_text = sanitize_strategy_id(os.getenv("OMS_STRATEGY_ID", "PHF001"))
    strategy_id_obj = StrategyId(strategy_id_text)
    strategy_name = _as_name_str(strategy_id_obj)

    params = set(inspect.signature(StrategyConfig).parameters.keys())
    kwargs = {
        "strategy_id": strategy_id_obj,
        "manage_contingent_orders": True,
        "manage_gtd_expiry": True,
    }
    if "name" in params:
        kwargs["name"] = _as_name_str(strategy_name)
    if "order_id_tag" in params:
        kwargs["order_id_tag"] = _as_name_str(strategy_name)
    if "external_order_claim_tag" in params:
        kwargs["external_order_claim_tag"] = _as_name_str(strategy_name)

    filtered = {k: v for k, v in kwargs.items() if k in params}

    try:
        cfg = StrategyConfig(**filtered)
    except TypeError as exc:
        msg = str(exc)
        if "Expected a str" in msg and "StrategyId" in msg and "strategy_id" in filtered:
            filtered["strategy_id"] = strategy_id_text
            cfg = StrategyConfig(**filtered)
        else:
            raise

    cfg_name = getattr(cfg, "name", strategy_name)
    print(f"strategy_id={strategy_id_text}")
    print(f"cfg.name={cfg_name!r}")
    print(f"cfg.name.type={type(cfg_name)}")

    if not isinstance(cfg_name, str):
        print("FAIL: cfg.name is not str")
        return 2

    print("OK: cfg.name is str")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
