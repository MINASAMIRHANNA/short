#!/usr/bin/env python3
from __future__ import annotations

import inspect
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from oms.config import sanitize_strategy_id


def main() -> int:
    try:
        from nautilus_trader.config import StrategyConfig
        from nautilus_trader.model.identifiers import StrategyId
    except Exception as exc:
        print(f"smoke skip: nautilus_trader import failed err={exc}")
        return 1

    raw = os.getenv("OMS_STRATEGY_ID", "PHF001")
    strategy_id_text = sanitize_strategy_id(raw)
    strategy_id_obj = StrategyId(strategy_id_text)

    params = set(inspect.signature(StrategyConfig).parameters.keys())
    kwargs = {}
    if "strategy_id" in params:
        kwargs["strategy_id"] = strategy_id_obj
    if "name" in params:
        kwargs["name"] = str(strategy_id_obj)
    if "order_id_tag" in params:
        kwargs["order_id_tag"] = str(strategy_id_obj)
    if "manage_contingent_orders" in params:
        kwargs["manage_contingent_orders"] = True
    if "manage_gtd_expiry" in params:
        kwargs["manage_gtd_expiry"] = True

    try:
        cfg = StrategyConfig(**kwargs)
    except TypeError as exc:
        # Fallback for versions that expect string strategy_id
        msg = str(exc)
        if "Expected a str" in msg and "StrategyId" in msg and "strategy_id" in kwargs:
            kwargs["strategy_id"] = strategy_id_text
            cfg = StrategyConfig(**kwargs)
        else:
            raise

    name_value = getattr(cfg, "name", kwargs.get("name", ""))
    print(f"strategy_id={strategy_id_text}")
    print(f"cfg.name={name_value!r}")
    print(f"cfg.name.type={type(name_value)}")
    if not isinstance(name_value, str):
        print("FAIL: cfg.name is not str")
        return 2

    print("OK: cfg.name is str")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
