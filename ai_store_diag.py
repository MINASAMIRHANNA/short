#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import time
from datetime import datetime
from datetime import timezone
from typing import Any

import httpx

from ai_store import PumpAIStore
from binance_rest import BinanceFuturesREST
from config import load_ai_gatekeeper_config


EXPECTED_LABEL_PK = ["candidate_id", "horizon_min"]
EXPECTED_LABEL_COLUMNS = {
    "candidate_id",
    "horizon_min",
    "mfe_pct",
    "mae_pct",
    "strong_pump",
    "computed_ts_ms",
    "label",
    "reason",
    "entry_ref_price",
    "max_up_pct",
    "max_dd_pct",
    "labeled_ts_utc",
}


def _utc_ms() -> int:
    return int(time.time() * 1000)


def _iso_from_ms(value: int | None) -> str | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value) / 1000.0, tz=timezone.utc).isoformat()
    except Exception:
        return None


def _to_rest_symbol(symbol: str) -> str:
    value = str(symbol or "").upper().strip()
    for suffix in ("-PERP.BINANCE", "-PERP"):
        if value.endswith(suffix):
            return value[: -len(suffix)]
    return value


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def _safe_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value).strip()
    if not text:
        return None
    if text.isdigit() or (text.startswith("-") and text[1:].isdigit()):
        try:
            return int(text)
        except Exception:
            return None
    try:
        return int(float(text))
    except Exception:
        return None


def _labels_schema_status(conn: sqlite3.Connection) -> tuple[bool, str, list[dict[str, Any]]]:
    info_rows = conn.execute("PRAGMA table_info(labels)").fetchall()
    info: list[dict[str, Any]] = []
    for row in info_rows:
        info.append(
            {
                "cid": int(row["cid"]),
                "name": str(row["name"]),
                "type": str(row["type"]),
                "notnull": int(row["notnull"]),
                "dflt_value": row["dflt_value"],
                "pk": int(row["pk"]),
            }
        )

    if not info:
        return False, "labels table not found", info

    cols = {row["name"] for row in info}
    missing = sorted(EXPECTED_LABEL_COLUMNS - cols)
    pk_cols = [row["name"] for row in sorted(info, key=lambda x: x["pk"]) if int(row["pk"]) > 0]
    if missing:
        return False, f"missing columns: {','.join(missing)}", info
    if pk_cols != EXPECTED_LABEL_PK:
        return False, f"pk mismatch expected={EXPECTED_LABEL_PK} actual={pk_cols}", info
    return True, "ok", info


def get_db_stats(db_path: str) -> dict[str, Any]:
    stats: dict[str, Any] = {
        "db_path": db_path,
        "db_exists": os.path.exists(db_path),
        "tables": [],
        "candidates_total": 0,
        "labeled_total": 0,
        "pos_label_count": 0,
        "neg_label_count": 0,
        "strong_pump_pos_count": 0,
        "pos_count": 0,
        "neg_count": 0,
        "pending_count": 0,
        "computed_count": 0,
        "ambiguous_count": 0,
        "insufficient_bars_count": 0,
        "last_candidate_ts_ms": None,
        "last_candidate_ts": None,
        "last_label_ts_ms": None,
        "last_label_ts": None,
        "labels_pk_columns": [],
        "labels_schema_info": [],
        "labels_by_horizon": [],
        "labels_sample": [],
        "SCHEMA_OK": False,
        "schema_mismatch": "labels table not found",
    }

    if not os.path.exists(db_path):
        return stats

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        table_rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name ASC"
        ).fetchall()
        tables = [str(row["name"]) for row in table_rows]
        stats["tables"] = tables

        if "candidates" in tables:
            row = conn.execute(
                "SELECT COUNT(1) AS n, MAX(ts_ms) AS last_ts FROM candidates"
            ).fetchone()
            if row is not None:
                stats["candidates_total"] = int(row["n"] or 0)
                stats["last_candidate_ts_ms"] = int(row["last_ts"]) if row["last_ts"] is not None else None
                stats["last_candidate_ts"] = _iso_from_ms(stats["last_candidate_ts_ms"])

        if "labels" in tables:
            schema_ok, schema_msg, labels_info = _labels_schema_status(conn)
            stats["SCHEMA_OK"] = schema_ok
            stats["schema_mismatch"] = schema_msg
            stats["labels_schema_info"] = labels_info
            stats["labels_pk_columns"] = [
                row["name"]
                for row in sorted(labels_info, key=lambda x: x["pk"])
                if int(row["pk"]) > 0
            ]

            row = conn.execute(
                """
                SELECT
                  COUNT(1) AS n_total,
                  SUM(CASE WHEN label = 1 THEN 1 ELSE 0 END) AS n_pos_label,
                  SUM(CASE WHEN label = 0 THEN 1 ELSE 0 END) AS n_neg_label,
                  SUM(CASE WHEN strong_pump = 1 THEN 1 ELSE 0 END) AS n_strong_pump_pos,
                  SUM(
                    CASE
                      WHEN label IS NULL AND (reason IS NULL OR TRIM(reason) = '')
                      THEN 1
                      ELSE 0
                    END
                  ) AS n_pending,
                  SUM(
                    CASE
                      WHEN label IN (0,1)
                        OR (reason IS NOT NULL AND max_up_pct IS NOT NULL AND max_dd_pct IS NOT NULL)
                      THEN 1
                      ELSE 0
                    END
                  ) AS n_computed,
                  SUM(CASE WHEN label IS NULL AND LOWER(COALESCE(reason, '')) LIKE 'ambiguous%' THEN 1 ELSE 0 END) AS n_ambiguous,
                  SUM(CASE WHEN label IS NULL AND LOWER(COALESCE(reason, '')) = 'insufficient_bars' THEN 1 ELSE 0 END) AS n_insufficient,
                  MAX(
                    CASE
                      WHEN typeof(computed_ts_ms) = 'integer' THEN computed_ts_ms
                      ELSE NULL
                    END
                  ) AS last_label_ts
                FROM labels
                """
            ).fetchone()
            if row is not None:
                stats["labeled_total"] = int(row["n_total"] or 0)
                stats["pos_label_count"] = int(row["n_pos_label"] or 0)
                stats["neg_label_count"] = int(row["n_neg_label"] or 0)
                stats["strong_pump_pos_count"] = int(row["n_strong_pump_pos"] or 0)
                # Backward-compatible aliases.
                stats["pos_count"] = int(stats["pos_label_count"])
                stats["neg_count"] = int(stats["neg_label_count"])
                stats["pending_count"] = int(row["n_pending"] or 0)
                stats["computed_count"] = int(row["n_computed"] or 0)
                stats["ambiguous_count"] = int(row["n_ambiguous"] or 0)
                stats["insufficient_bars_count"] = int(row["n_insufficient"] or 0)
                stats["last_label_ts_ms"] = _safe_int(row["last_label_ts"])
                stats["last_label_ts"] = _iso_from_ms(stats["last_label_ts_ms"])
                bad_ts = conn.execute(
                    "SELECT COUNT(1) AS n_bad FROM labels WHERE typeof(computed_ts_ms) <> 'integer'"
                ).fetchone()
                stats["labels_bad_computed_ts_count"] = int((bad_ts["n_bad"] if bad_ts is not None else 0) or 0)

            by_horizon = conn.execute(
                """
                SELECT horizon_min, COUNT(1) AS n
                FROM labels
                GROUP BY horizon_min
                ORDER BY horizon_min ASC
                """
            ).fetchall()
            stats["labels_by_horizon"] = [
                {"horizon_min": int(r["horizon_min"]), "count": int(r["n"])}
                for r in by_horizon
            ]

            sample = conn.execute(
                """
                SELECT candidate_id, horizon_min, label, strong_pump, reason, max_up_pct, max_dd_pct, computed_ts_ms
                FROM labels
                ORDER BY
                  CASE
                    WHEN typeof(computed_ts_ms) = 'integer' THEN computed_ts_ms
                    ELSE -1
                  END DESC
                LIMIT 5
                """
            ).fetchall()
            stats["labels_sample"] = [
                {
                    "candidate_id": str(r["candidate_id"]),
                    "horizon_min": int(r["horizon_min"]),
                    "label": None if r["label"] is None else int(r["label"]),
                    "strong_pump": None if r["strong_pump"] is None else int(r["strong_pump"]),
                    "reason": None if r["reason"] is None else str(r["reason"]),
                    "max_up_pct": None if r["max_up_pct"] is None else float(r["max_up_pct"]),
                    "max_dd_pct": None if r["max_dd_pct"] is None else float(r["max_dd_pct"]),
                    "computed_ts_ms": _safe_int(r["computed_ts_ms"]) or 0,
                }
                for r in sample
            ]
    finally:
        conn.close()

    return stats


async def backfill_pending_labels(
    *,
    db_path: str,
    horizon_min: int,
    limit: int,
) -> dict[str, Any]:
    cfg = load_ai_gatekeeper_config()
    store = PumpAIStore(db_path)
    lookback_ms = int(cfg.ai_label_lookback_days * 24 * 60 * 60 * 1000)
    cutoff = _utc_ms() - int(horizon_min * 60_000)
    before = store.label_counts(horizon_min=horizon_min)
    rows = store.pending_label_rows(
        horizon_min=horizon_min,
        cutoff_ts_ms=cutoff,
        limit=max(1, int(limit)),
        lookback_ms=lookback_ms,
    )

    result: dict[str, Any] = {
        "requested_limit": int(limit),
        "selected_pending_rows": len(rows),
        "processed": 0,
        "positive": 0,
        "negative": 0,
        "ambiguous": 0,
        "insufficient_bars": 0,
        "errors": 0,
        "horizon_min": int(horizon_min),
        "label_pos_up_pct": float(cfg.label_pos_up_pct),
        "label_neg_up_pct": float(cfg.label_neg_up_pct),
        "label_max_dd_pct": float(cfg.label_max_dd_pct),
    }

    if not rows:
        after = store.label_counts(horizon_min=horizon_min)
        store.close()
        result["before"] = before
        result["after"] = after
        return result

    client = httpx.AsyncClient(timeout=cfg.http_timeout)
    rest = BinanceFuturesREST(
        client=client,
        key="",
        secret="",
        base=cfg.binance_fapi_http_base,
        timeout=cfg.http_timeout,
        working_type_default="MARK_PRICE",
    )

    pos_up_pct = float(cfg.label_pos_up_pct)
    neg_up_pct = float(cfg.label_neg_up_pct)
    max_dd_abs_pct = float(cfg.label_max_dd_pct)

    try:
        try:
            await rest.ping_time_sync()
        except Exception:
            pass

        for row in rows:
            candidate_id = str(row["candidate_id"])
            symbol = _to_rest_symbol(str(row["symbol"]))
            direction = str(row["direction"]).upper()
            candidate_ts = int(row["ts_ms"])
            row_horizon = int(row.get("horizon_min") or horizon_min)
            end_ts = candidate_ts + int(row_horizon * 60_000)

            limit_kl = max(12, row_horizon + 4)
            try:
                kl = await rest.klines(
                    symbol=symbol,
                    interval="1m",
                    limit=limit_kl,
                    start_time=candidate_ts,
                    end_time=end_ts + 60_000,
                )
            except Exception:
                store.upsert_label(
                    candidate_id=candidate_id,
                    label=None,
                    reason="insufficient_bars",
                    entry_ref_price=None,
                    max_up_pct=None,
                    max_dd_pct=None,
                    horizon_min=row_horizon,
                )
                result["processed"] += 1
                result["insufficient_bars"] += 1
                continue

            if not isinstance(kl, list) or len(kl) < 2:
                store.upsert_label(
                    candidate_id=candidate_id,
                    label=None,
                    reason="insufficient_bars",
                    entry_ref_price=None,
                    max_up_pct=None,
                    max_dd_pct=None,
                    horizon_min=row_horizon,
                )
                result["processed"] += 1
                result["insufficient_bars"] += 1
                continue

            try:
                trigger_price = _safe_float(row.get("trigger_price"), 0.0)
                entry_ref = trigger_price if trigger_price > 0 else _safe_float(kl[0][4], 0.0)
                highs = [_safe_float(k[2], 0.0) for k in kl]
                lows = [_safe_float(k[3], 0.0) for k in kl]
            except Exception:
                store.upsert_label(
                    candidate_id=candidate_id,
                    label=None,
                    reason="insufficient_bars",
                    entry_ref_price=None,
                    max_up_pct=None,
                    max_dd_pct=None,
                    horizon_min=row_horizon,
                )
                result["processed"] += 1
                result["insufficient_bars"] += 1
                continue

            if entry_ref <= 0:
                store.upsert_label(
                    candidate_id=candidate_id,
                    label=None,
                    reason="insufficient_bars",
                    entry_ref_price=None,
                    max_up_pct=None,
                    max_dd_pct=None,
                    horizon_min=row_horizon,
                )
                result["processed"] += 1
                result["insufficient_bars"] += 1
                continue

            max_high = max(highs)
            min_low = min(lows)
            if direction == "SHORT":
                favorable_pct = (entry_ref - min_low) / entry_ref * 100.0
                dd_abs_pct = max(0.0, (max_high - entry_ref) / entry_ref * 100.0)
            elif direction == "LONG":
                favorable_pct = (max_high - entry_ref) / entry_ref * 100.0
                dd_abs_pct = max(0.0, (entry_ref - min_low) / entry_ref * 100.0)
            else:
                store.upsert_label(
                    candidate_id=candidate_id,
                    label=None,
                    reason="unsupported_direction",
                    entry_ref_price=entry_ref,
                    max_up_pct=None,
                    max_dd_pct=None,
                    horizon_min=row_horizon,
                )
                result["processed"] += 1
                result["errors"] += 1
                continue

            max_dd_pct = -dd_abs_pct
            label: int | None
            reason: str
            if favorable_pct >= pos_up_pct and max_dd_pct >= -max_dd_abs_pct:
                label = 1
                reason = "success"
                result["positive"] += 1
            elif favorable_pct < neg_up_pct or max_dd_pct < -max_dd_abs_pct:
                label = 0
                reason = "fail"
                result["negative"] += 1
            else:
                label = None
                reason = "ambiguous"
                result["ambiguous"] += 1

            store.upsert_label(
                candidate_id=candidate_id,
                label=label,
                reason=reason,
                entry_ref_price=entry_ref,
                max_up_pct=favorable_pct,
                max_dd_pct=max_dd_pct,
                horizon_min=row_horizon,
                mfe_pct=favorable_pct,
                mae_pct=max_dd_pct,
            )
            result["processed"] += 1
    finally:
        await client.aclose()
        after = store.label_counts(horizon_min=horizon_min)
        store.close()

    result["before"] = before
    result["after"] = after
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Print ai gatekeeper SQLite diagnostics")
    parser.add_argument("--db", default="/app/state/pump_ai.sqlite")
    parser.add_argument("--backfill-labels", action="store_true")
    parser.add_argument("--limit", type=int, default=5000)
    parser.add_argument("--horizon-min", type=int, default=None)
    args = parser.parse_args()

    if args.backfill_labels:
        cfg = load_ai_gatekeeper_config()
        horizon = int(args.horizon_min if args.horizon_min is not None else cfg.label_horizon_min)
        backfill = asyncio.run(
            backfill_pending_labels(
                db_path=args.db,
                horizon_min=max(1, horizon),
                limit=max(1, int(args.limit)),
            )
        )
        payload = {
            "action": "backfill_labels",
            "db_path": args.db,
            "result": backfill,
            "stats": get_db_stats(args.db),
        }
        print(json.dumps(payload, separators=(",", ":"), sort_keys=True), flush=True)
        return

    print(json.dumps(get_db_stats(args.db), separators=(",", ":"), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
