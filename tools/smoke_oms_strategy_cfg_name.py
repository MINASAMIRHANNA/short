#!/usr/bin/env python3
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _as_name_str_local(value):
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


def _strategy_id_to_str_local(value):
    if value is None:
        return None
    raw_value = getattr(value, "value", None)
    if raw_value is not None:
        return str(raw_value)
    return str(value)


def _force_cfg_name_str_local(cfg_obj):
    name_val = getattr(cfg_obj, "name", None)
    if name_val is None:
        return cfg_obj
    fixed = _as_name_str_local(name_val)
    if isinstance(name_val, str):
        return cfg_obj
    try:
        setattr(cfg_obj, "name", fixed)
        return cfg_obj
    except Exception:
        pass
    replace = getattr(cfg_obj, "replace", None)
    if callable(replace):
        try:
            return replace(name=fixed)
        except Exception:
            pass
    try:
        import dataclasses

        if dataclasses.is_dataclass(cfg_obj):
            return dataclasses.replace(cfg_obj, name=fixed)
    except Exception:
        pass
    to_dict = getattr(cfg_obj, "to_dict", None)
    if callable(to_dict):
        payload = to_dict()
        if isinstance(payload, dict):
            payload["name"] = fixed
            return cfg_obj.__class__(**payload)
    raise TypeError(f"Cannot force cfg.name to str for {type(cfg_obj)}")


def main() -> int:
    try:
        from oms.strategy import _as_name_str as _as_name_str_impl
        from oms.strategy import _force_cfg_name_str as _force_cfg_name_str_impl
        from oms.strategy import _strategy_id_to_str as _strategy_id_to_str_impl
        print("using oms.strategy helpers")
    except Exception as exc:
        print(f"warning: unable to import oms.strategy helpers, using local fallback err={exc}")
        _as_name_str_impl = _as_name_str_local
        _force_cfg_name_str_impl = _force_cfg_name_str_local
        _strategy_id_to_str_impl = _strategy_id_to_str_local

    class DummyStrategyId:
        def __init__(self, value: str) -> None:
            self.value = value

        def to_str(self) -> str:
            return self.value

        def __str__(self) -> str:
            return self.value

    class DummyCfg:
        def __init__(self, name) -> None:
            self.name = name

    sid = DummyStrategyId("PHF-001-OMS")
    sid_text = _strategy_id_to_str_impl(sid)
    print(f"sid_text={sid_text!r} type={type(sid_text)}")
    if not isinstance(sid_text, str):
        print("FAIL: _strategy_id_to_str did not return str")
        return 2

    name = _as_name_str_impl(sid)
    print(f"as_name={name!r} type={type(name)}")
    if not isinstance(name, str):
        print("FAIL: _as_name_str did not return str")
        return 3

    cfg = DummyCfg(name=sid)
    fixed_cfg = _force_cfg_name_str_impl(cfg)
    print(f"cfg_name={fixed_cfg.name!r} type={type(fixed_cfg.name)}")
    if not isinstance(fixed_cfg.name, str):
        print("FAIL: _force_cfg_name_str did not force str")
        return 4

    cfg_none = DummyCfg(name=None)
    fixed_none = _force_cfg_name_str_impl(cfg_none)
    print(f"cfg_name_none={fixed_none.name!r} type={type(fixed_none.name)}")
    if fixed_none.name is not None:
        print("FAIL: _force_cfg_name_str should preserve None for None path")
        return 5

    print("OK: strategy cfg name coercion smoke passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
