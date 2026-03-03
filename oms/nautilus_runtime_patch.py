#!/usr/bin/env python3
from __future__ import annotations

import inspect
from datetime import datetime
from datetime import timezone
from typing import Any


class _QuantityMemShim:
    __slots__ = ("raw", "precision")

    def __init__(self, raw: int, precision: int) -> None:
        self.raw = int(raw)
        self.precision = int(precision)


def _coerce_qty_from_text(quantity: Any) -> tuple[int, int]:
    text = str(quantity).strip().replace(",", "").replace("_", "")
    if "." in text:
        frac = text.split(".", 1)[1]
        precision = len(frac)
    else:
        precision = 0
    try:
        raw = int(round(float(text) * (10**precision)))
    except Exception:
        raw = 0
    return raw, precision


def _qty_raw_precision(quantity: Any) -> tuple[int, int]:
    mem = getattr(quantity, "_mem", None)
    if mem is not None:
        raw = getattr(mem, "raw", None)
        precision = getattr(mem, "precision", None)
        if raw is not None:
            try:
                return int(raw), int(precision or 0)
            except Exception:
                pass
    for name in ("as_int", "to_raw", "raw"):
        fn = getattr(quantity, name, None)
        if callable(fn):
            try:
                value = fn()
                return int(value), 0
            except Exception:
                continue
    return _coerce_qty_from_text(quantity)


def _log_warn(logger: Any, msg: str) -> None:
    try:
        if logger is not None and hasattr(logger, "warning"):
            logger.warning(msg)
            return
    except Exception:
        pass
    print(msg, flush=True)


def _log_err(logger: Any, msg: str) -> None:
    try:
        if logger is not None and hasattr(logger, "error"):
            logger.error(msg)
            return
    except Exception:
        pass
    print(msg, flush=True)


def _tif_name(value: Any) -> str:
    if value is None:
        return ""
    name = getattr(value, "name", None)
    if name:
        return str(name).upper()
    raw = getattr(value, "value", None)
    if raw is not None:
        return str(raw).upper()
    return str(value).upper()


def _to_ns_from_dt(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        try:
            dt = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
            return int(dt.timestamp() * 1_000_000_000)
        except Exception:
            return None
    return None


def _report_expire_ns(report: Any) -> int | None:
    raw = getattr(report, "expire_time_ns", None)
    if raw is not None:
        try:
            return int(raw)
        except Exception:
            pass
    return _to_ns_from_dt(getattr(report, "expire_time", None))


def _is_invalid_gtd_report(report: Any) -> bool:
    if _tif_name(getattr(report, "time_in_force", None)) != "GTD":
        return False
    expire_ns = _report_expire_ns(report)
    if expire_ns is None:
        return True
    return int(expire_ns) <= 0


def _sanitize_gtd_report(report: Any, *, logger: Any = None, source: str = "unknown") -> Any:
    if report is None or not _is_invalid_gtd_report(report):
        return report
    client_order_id = getattr(report, "client_order_id", None)
    instrument_id = getattr(report, "instrument_id", None)
    expire_ns = _report_expire_ns(report)
    _log_warn(
        logger,
        "[OMS] GTD epoch sanitizer applied "
        f"source={source} client_order_id={client_order_id} instrument_id={instrument_id} "
        f"time_in_force=GTD expire_time_ns={expire_ns} fallback_tif=GTC",
    )
    try:
        from nautilus_trader.model.enums import TimeInForce  # type: ignore

        setattr(report, "time_in_force", TimeInForce.GTC)
    except Exception:
        return report
    try:
        setattr(report, "expire_time", None)
    except Exception:
        pass
    return report


def _is_gtd_epoch_value_error(exc: Exception) -> bool:
    text = str(exc)
    return "expire_time_ns" in text and "UNIX epoch" in text


def _safe_reconcile_call(
    reconcile_fn: Any,
    engine: Any,
    report: Any,
    *,
    logger: Any = None,
) -> bool:
    candidate = _sanitize_gtd_report(report, logger=logger, source="ExecutionEngine.reconcile_execution_report.pre")
    try:
        return bool(reconcile_fn(engine, candidate))
    except ValueError as exc:
        if not _is_gtd_epoch_value_error(exc):
            raise
        client_order_id = getattr(candidate, "client_order_id", None)
        instrument_id = getattr(candidate, "instrument_id", None)
        expire_ns = _report_expire_ns(candidate)
        _log_warn(
            logger,
            "[OMS] reconcile skipped invalid GTD report "
            f"client_order_id={client_order_id} instrument_id={instrument_id} "
            f"expire_time_ns={expire_ns} err={exc}",
        )
        return False
    except Exception as exc:
        _log_err(logger, f"[OMS] reconcile report dropped err={exc}")
        return False


def _normalize_order_status_report_init(args: tuple[Any, ...], kwargs: dict[str, Any]) -> tuple[list[Any], dict[str, Any], bool]:
    normalized = list(args)
    out_kwargs = dict(kwargs)

    tif = out_kwargs.get("time_in_force")
    if tif is None and len(normalized) > 5:
        tif = normalized[5]

    expire_time = out_kwargs.get("expire_time")
    if "expire_time" not in out_kwargs and len(normalized) > 19:
        expire_time = normalized[19]

    expire_ns = _to_ns_from_dt(expire_time)
    invalid = _tif_name(tif) == "GTD" and (expire_time is None or (expire_ns is not None and expire_ns <= 0))
    if not invalid:
        return normalized, out_kwargs, False

    try:
        from nautilus_trader.model.enums import TimeInForce  # type: ignore
    except Exception:
        return normalized, out_kwargs, False

    if "time_in_force" in out_kwargs:
        out_kwargs["time_in_force"] = TimeInForce.GTC
    elif len(normalized) > 5:
        normalized[5] = TimeInForce.GTC
    out_kwargs["expire_time"] = None
    if len(normalized) > 19:
        normalized[19] = None
    return normalized, out_kwargs, True


def apply_runtime_patches() -> None:
    try:
        import nautilus_trader.adapters.binance.futures.schemas.user as user_mod  # type: ignore
        from nautilus_trader.model.objects import Quantity  # type: ignore
    except Exception as exc:
        print(f"[OMS] runtime patch skipped reason=nautilus_import_failed err={exc}", flush=True)
        return

    # Patch 1: Quantity._mem compatibility shim.
    try:
        if not hasattr(Quantity, "_mem"):
            def _quantity_mem(self: Any) -> Any:
                raw, precision = _coerce_qty_from_text(self)
                return _QuantityMemShim(raw=raw, precision=precision)

            setattr(Quantity, "_mem", property(_quantity_mem))
            print("[OMS] runtime patch applied target=Quantity._mem (compat shim)", flush=True)
    except Exception as exc:
        print(f"[OMS] runtime patch skipped target=Quantity._mem err={exc}", flush=True)

    # Patch 2: ALGO_UPDATE crash recovery for Quantity._mem shape changes.
    target_cls = getattr(user_mod, "BinanceFuturesAlgoUpdateMsg", None)
    if target_cls is not None:
        original = getattr(target_cls, "_handle_algo_finished", None)
        if original is not None and callable(original) and not getattr(original, "_oms_qty_patch_applied", False):

            try:
                patched_lines = inspect.getsource(original).splitlines()
            except Exception:
                patched_lines = []

            def patched(self: Any, exec_client: Any, order: Any, strategy_id: Any, instrument_id: Any, client_order_id: Any, venue_order_id: Any, ts_event: int) -> Any:
                try:
                    return original(self, exec_client, order, strategy_id, instrument_id, client_order_id, venue_order_id, ts_event)
                except AttributeError as exc:
                    if "_mem" not in str(exc):
                        raise
                    try:
                        exec_client._triggered_algo_order_ids.discard(client_order_id)
                    except Exception:
                        pass
                    try:
                        order_status, filled_qty, avg_px = self._resolve_finished_status()
                    except Exception as inner:
                        _log_err(exec_client._log, f"ALGO_UPDATE parse fallback failed client_order_id={client_order_id} err={inner}")
                        return None

                    try:
                        if order.is_closed:
                            return None
                    except Exception:
                        pass

                    try:
                        order_qty_raw, order_precision = _qty_raw_precision(order.quantity)
                        local_filled_raw, _ = _qty_raw_precision(order.filled_qty)
                        finished_filled_raw, finished_precision = _qty_raw_precision(filled_qty)
                        precision = max(order_precision, finished_precision)
                    except Exception as inner:
                        _log_err(exec_client._log, f"ALGO_UPDATE qty fallback failed client_order_id={client_order_id} err={inner}")
                        return None

                    if order_status == user_mod.OrderStatus.FILLED and getattr(order, "is_open", False):
                        remaining_raw = max(0, order_qty_raw - local_filled_raw)
                        if remaining_raw > 0 and avg_px is not None:
                            remaining_qty = Quantity.from_raw(remaining_raw, precision)
                            self._emit_synthetic_fill(
                                exec_client,
                                order,
                                strategy_id,
                                instrument_id,
                                client_order_id,
                                venue_order_id,
                                remaining_qty,
                                avg_px,
                                ts_event,
                            )
                        else:
                            exec_client.generate_order_canceled(
                                strategy_id=strategy_id,
                                instrument_id=instrument_id,
                                client_order_id=client_order_id,
                                venue_order_id=venue_order_id,
                                ts_event=ts_event,
                            )
                        return None

                    if order_status == user_mod.OrderStatus.PARTIALLY_FILLED:
                        if getattr(order, "is_open", False) and finished_filled_raw > local_filled_raw and avg_px is not None:
                            missing_qty = Quantity.from_raw(max(0, finished_filled_raw - local_filled_raw), precision)
                            self._emit_synthetic_fill(
                                exec_client,
                                order,
                                strategy_id,
                                instrument_id,
                                client_order_id,
                                venue_order_id,
                                missing_qty,
                                avg_px,
                                ts_event,
                            )
                        exec_client.generate_order_canceled(
                            strategy_id=strategy_id,
                            instrument_id=instrument_id,
                            client_order_id=client_order_id,
                            venue_order_id=venue_order_id,
                            ts_event=ts_event,
                        )
                        return None

                    if getattr(order, "is_open", False):
                        exec_client.generate_order_canceled(
                            strategy_id=strategy_id,
                            instrument_id=instrument_id,
                            client_order_id=client_order_id,
                            venue_order_id=venue_order_id,
                            ts_event=ts_event,
                        )
                    return None
                except Exception as exc:
                    _log_err(
                        getattr(exec_client, "_log", None),
                        f"ALGO_UPDATE runtime patch recovered and dropped event client_order_id={client_order_id} err={exc}",
                    )
                    return None

            patched._oms_qty_patch_applied = True  # type: ignore[attr-defined]
            setattr(target_cls, "_handle_algo_finished", patched)
            print(
                f"[OMS] runtime patch applied target=BinanceFuturesAlgoUpdateMsg._handle_algo_finished "
                f"original_lines={len(patched_lines)}",
                flush=True,
            )

    # Patch 3: sanitize invalid GTD reports at Binance schema parse stage.
    def _patch_report_builder(cls: Any, method_name: str) -> None:
        if cls is None:
            return
        meth = getattr(cls, method_name, None)
        if meth is None or not callable(meth) or getattr(meth, "_oms_gtd_parse_patch_applied", False):
            return

        def wrapped(self: Any, *args: Any, **kwargs: Any) -> Any:
            report = meth(self, *args, **kwargs)
            return _sanitize_gtd_report(report, logger=None, source=f"{cls.__name__}.{method_name}")

        wrapped._oms_gtd_parse_patch_applied = True  # type: ignore[attr-defined]
        setattr(cls, method_name, wrapped)
        print(f"[OMS] runtime patch applied target={cls.__name__}.{method_name}", flush=True)

    _patch_report_builder(getattr(user_mod, "BinanceFuturesOrderData", None), "parse_to_order_status_report")
    _patch_report_builder(getattr(user_mod, "BinanceFuturesAlgoOrderData", None), "_parse_to_order_status_report")

    # Patch 4: instrument-miss safety for WS update handlers.
    def _patch_event_handler(cls: Any, method_name: str) -> None:
        if cls is None:
            return
        meth = getattr(cls, method_name, None)
        if meth is None or not callable(meth) or getattr(meth, "_oms_instrument_patch_applied", False):
            return

        def wrapped(self: Any, exec_client: Any, *args: Any, **kwargs: Any) -> Any:
            try:
                return meth(self, exec_client, *args, **kwargs)
            except ValueError as exc:
                text = str(exc)
                if "instrument not found in cache" not in text:
                    raise
                symbol = getattr(self, "s", "")
                _log_warn(
                    getattr(exec_client, "_log", None),
                    f"[OMS] instrument cache miss recovered handler={cls.__name__}.{method_name} symbol={symbol} err={exc}",
                )
                return None
            except Exception as exc:
                if "_mem" in str(exc):
                    _log_warn(
                        getattr(exec_client, "_log", None),
                        f"[OMS] ws event recovered handler={cls.__name__}.{method_name} reason=quantity_mem_compat",
                    )
                    return None
                _log_err(
                    getattr(exec_client, "_log", None),
                    f"[OMS] ws event dropped handler={cls.__name__}.{method_name} err={exc}",
                )
                return None

        wrapped._oms_instrument_patch_applied = True  # type: ignore[attr-defined]
        setattr(cls, method_name, wrapped)
        print(f"[OMS] runtime patch applied target={cls.__name__}.{method_name}", flush=True)

    _patch_event_handler(getattr(user_mod, "BinanceFuturesOrderData", None), "handle_order_trade_update")
    _patch_event_handler(getattr(user_mod, "BinanceFuturesAlgoOrderData", None), "handle_algo_update")

    # Patch 5: sanitize GTD expiry at report construction boundary.
    try:
        from nautilus_trader.execution.reports import OrderStatusReport  # type: ignore
    except Exception as exc:
        print(f"[OMS] runtime patch skipped reason=order_status_report_import_failed err={exc}", flush=True)
        return

    init_fn = getattr(OrderStatusReport, "__init__", None)
    if init_fn is None or not callable(init_fn) or getattr(init_fn, "_oms_gtd_epoch_patch_applied", False):
        return

    def patched_init(self: Any, *args: Any, **kwargs: Any) -> None:
        norm_args, norm_kwargs, changed = _normalize_order_status_report_init(args, kwargs)
        if changed:
            _log_warn(
                None,
                "[OMS] GTD epoch sanitizer applied "
                f"source=OrderStatusReport.__init__ client_order_id={norm_kwargs.get('client_order_id')} fallback_tif=GTC",
            )
        init_fn(self, *norm_args, **norm_kwargs)
        _sanitize_gtd_report(self, logger=None, source="OrderStatusReport.__init__.post")

    patched_init._oms_gtd_epoch_patch_applied = True  # type: ignore[attr-defined]
    setattr(OrderStatusReport, "__init__", patched_init)
    print("[OMS] runtime patch applied target=OrderStatusReport.__init__", flush=True)
