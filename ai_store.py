#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
import uuid
from datetime import datetime
from datetime import timezone
from typing import Any


def utc_ms() -> int:
    return int(time.time() * 1000)


def iso_utc_from_ms(value_ms: int) -> str:
    return datetime.fromtimestamp(value_ms / 1000.0, tz=timezone.utc).isoformat()


EXPECTED_LABEL_COLUMNS: dict[str, str] = {
    "candidate_id": "TEXT NOT NULL",
    "horizon_min": "INTEGER NOT NULL",
    "mfe_pct": "REAL",
    "mae_pct": "REAL",
    "strong_pump": "INTEGER",
    "computed_ts_ms": "INTEGER NOT NULL",
    "label": "INTEGER",
    "reason": "TEXT",
    "entry_ref_price": "REAL",
    "max_up_pct": "REAL",
    "max_dd_pct": "REAL",
    "labeled_ts_utc": "TEXT",
}
EXPECTED_LABEL_PK_ORDER = ("candidate_id", "horizon_min")


class PumpAIStore:
    def __init__(self, path: str) -> None:
        self.path = path
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)

        self.conn = sqlite3.connect(path, timeout=30, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()

        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL;")
            self.conn.execute("PRAGMA synchronous=NORMAL;")
            self.conn.execute("PRAGMA busy_timeout=5000;")
            self.conn.execute("PRAGMA foreign_keys=ON;")
            self.conn.execute("PRAGMA temp_store=MEMORY;")
            self._create_tables()
            self._ensure_schema_compatibility()

    def close(self) -> None:
        with self.lock:
            self.conn.close()

    def _create_labels_table(self, table_name: str) -> None:
        self.conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS {table_name} (
                candidate_id TEXT NOT NULL,
                horizon_min INTEGER NOT NULL,
                mfe_pct REAL,
                mae_pct REAL,
                strong_pump INTEGER,
                computed_ts_ms INTEGER NOT NULL,
                label INTEGER,
                reason TEXT,
                entry_ref_price REAL,
                max_up_pct REAL,
                max_dd_pct REAL,
                labeled_ts_utc TEXT,
                PRIMARY KEY(candidate_id, horizon_min)
            )
            """
        )

    def _create_labels_indexes(self, table_name: str = "labels") -> None:
        self.conn.execute(
            f"CREATE INDEX IF NOT EXISTS idx_{table_name}_horizon ON {table_name}(horizon_min, computed_ts_ms)"
        )
        self.conn.execute(
            f"CREATE INDEX IF NOT EXISTS idx_{table_name}_comp_ts ON {table_name}(computed_ts_ms)"
        )

    def _create_tables(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS candidates (
                candidate_id TEXT PRIMARY KEY,
                ts_ms INTEGER NOT NULL,
                observed_ts_utc TEXT NOT NULL,
                symbol TEXT NOT NULL,
                direction TEXT NOT NULL,
                score REAL NOT NULL,
                trigger_price REAL,
                horizon_min INTEGER,
                target_pct REAL,
                max_dd_pct REAL,
                features_json TEXT NOT NULL,
                raw_json TEXT NOT NULL
            )
            """
        )
        self._create_labels_table("labels")
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS inferences (
                infer_id TEXT PRIMARY KEY,
                candidate_id TEXT NOT NULL,
                model_version TEXT NOT NULL,
                pump_prob REAL NOT NULL,
                decision TEXT NOT NULL,
                ts_ms INTEGER NOT NULL
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS training_runs (
                run_id TEXT PRIMARY KEY,
                model_version TEXT NOT NULL,
                trained_ts_utc TEXT NOT NULL,
                n_samples INTEGER NOT NULL,
                pos_rate REAL NOT NULL,
                metrics_json TEXT NOT NULL,
                model_path TEXT NOT NULL
            )
            """
        )
        # Backward-compatible table retained.
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS models (
                model_version TEXT PRIMARY KEY,
                created_ts_ms INTEGER NOT NULL,
                metrics_json TEXT NOT NULL,
                path TEXT NOT NULL
            )
            """
        )
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_candidates_ts ON candidates(ts_ms)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_inferences_ts ON inferences(ts_ms)")
        self.conn.commit()

    def _ensure_column(self, table: str, name: str, ddl: str) -> None:
        info = self._get_table_info(table)
        existing = {str(row["name"]) for row in info}
        if name in existing:
            return
        self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")

    def _get_table_info(self, table: str) -> list[sqlite3.Row]:
        cur = self.conn.execute(f"PRAGMA table_info({table})")
        return list(cur.fetchall())

    def _labels_pk_columns(self, info: list[sqlite3.Row]) -> list[str]:
        pairs: list[tuple[int, str]] = []
        for row in info:
            pk_ord = int(row["pk"] or 0)
            if pk_ord > 0:
                pairs.append((pk_ord, str(row["name"])))
        pairs.sort(key=lambda x: x[0])
        return [name for _, name in pairs]

    def _labels_needs_migration(self) -> bool:
        info = self._get_table_info("labels")
        if not info:
            return False
        existing_cols = {str(row["name"]) for row in info}
        missing = set(EXPECTED_LABEL_COLUMNS) - existing_cols
        if missing:
            return True
        pk_cols = self._labels_pk_columns(info)
        return tuple(pk_cols) != EXPECTED_LABEL_PK_ORDER

    def _default_horizon_min(self) -> int:
        raw = os.getenv("AI_PUMP_HORIZON_MIN")
        if raw is None:
            return 0
        try:
            return max(0, int(str(raw).strip()))
        except Exception:
            return 0

    def _migrate_labels_table(self, default_horizon: int) -> None:
        info = self._get_table_info("labels")
        if not info or not self._labels_needs_migration():
            return

        existing_cols = {str(row["name"]) for row in info}
        rows = self.conn.execute("SELECT * FROM labels").fetchall()
        try:
            self.conn.execute("BEGIN IMMEDIATE")
            self.conn.execute("DROP TABLE IF EXISTS labels_old")
            self.conn.execute("ALTER TABLE labels RENAME TO labels_old")
            self._create_labels_table("labels_new")

            for row in rows:
                candidate_id = row["candidate_id"] if "candidate_id" in existing_cols else None
                if candidate_id is None:
                    continue
                candidate_id = str(candidate_id).strip()
                if not candidate_id:
                    continue

                if "horizon_min" in existing_cols and row["horizon_min"] is not None:
                    horizon_min = int(row["horizon_min"])
                else:
                    horizon_min = int(default_horizon)

                def col(name: str, default: Any = None) -> Any:
                    if name not in existing_cols:
                        return default
                    return row[name]

                computed_ts = col("computed_ts_ms", 0)
                try:
                    computed_ts_int = int(computed_ts or 0)
                except Exception:
                    computed_ts_int = 0

                label_val = col("label", None)
                strong_pump_val = col("strong_pump", None)
                if strong_pump_val is None and label_val is not None:
                    try:
                        strong_pump_val = int(label_val)
                    except Exception:
                        strong_pump_val = None

                labeled_ts_utc = col("labeled_ts_utc", None)
                if labeled_ts_utc is None and computed_ts_int > 0:
                    labeled_ts_utc = iso_utc_from_ms(computed_ts_int)

                self.conn.execute(
                    """
                    INSERT INTO labels_new(
                        candidate_id, horizon_min, mfe_pct, mae_pct, strong_pump, computed_ts_ms,
                        label, reason, entry_ref_price, max_up_pct, max_dd_pct, labeled_ts_utc
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(candidate_id, horizon_min) DO UPDATE SET
                      mfe_pct=CASE
                        WHEN excluded.computed_ts_ms >= labels_new.computed_ts_ms THEN excluded.mfe_pct
                        ELSE labels_new.mfe_pct
                      END,
                      mae_pct=CASE
                        WHEN excluded.computed_ts_ms >= labels_new.computed_ts_ms THEN excluded.mae_pct
                        ELSE labels_new.mae_pct
                      END,
                      strong_pump=CASE
                        WHEN excluded.computed_ts_ms >= labels_new.computed_ts_ms THEN COALESCE(excluded.strong_pump, labels_new.strong_pump)
                        ELSE labels_new.strong_pump
                      END,
                      label=CASE
                        WHEN excluded.computed_ts_ms >= labels_new.computed_ts_ms THEN COALESCE(excluded.label, labels_new.label)
                        ELSE labels_new.label
                      END,
                      reason=CASE
                        WHEN excluded.computed_ts_ms >= labels_new.computed_ts_ms THEN COALESCE(excluded.reason, labels_new.reason)
                        ELSE labels_new.reason
                      END,
                      entry_ref_price=CASE
                        WHEN excluded.computed_ts_ms >= labels_new.computed_ts_ms THEN excluded.entry_ref_price
                        ELSE labels_new.entry_ref_price
                      END,
                      max_up_pct=CASE
                        WHEN excluded.computed_ts_ms >= labels_new.computed_ts_ms THEN excluded.max_up_pct
                        ELSE labels_new.max_up_pct
                      END,
                      max_dd_pct=CASE
                        WHEN excluded.computed_ts_ms >= labels_new.computed_ts_ms THEN excluded.max_dd_pct
                        ELSE labels_new.max_dd_pct
                      END,
                      labeled_ts_utc=CASE
                        WHEN excluded.computed_ts_ms >= labels_new.computed_ts_ms THEN COALESCE(excluded.labeled_ts_utc, labels_new.labeled_ts_utc)
                        ELSE labels_new.labeled_ts_utc
                      END,
                      computed_ts_ms=MAX(labels_new.computed_ts_ms, excluded.computed_ts_ms)
                    """,
                    (
                        candidate_id,
                        int(horizon_min),
                        col("mfe_pct", None),
                        col("mae_pct", None),
                        strong_pump_val,
                        computed_ts_int,
                        label_val,
                        col("reason", None),
                        col("entry_ref_price", None),
                        col("max_up_pct", None),
                        col("max_dd_pct", None),
                        labeled_ts_utc,
                    ),
                )

            self.conn.execute("DROP TABLE labels_old")
            self.conn.execute("ALTER TABLE labels_new RENAME TO labels")
            self._create_labels_indexes("labels")
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def _ensure_schema_compatibility(self) -> None:
        # Migration-safe additive columns for existing DBs.
        self._ensure_column("candidates", "observed_ts_utc", "TEXT")
        self._ensure_column("candidates", "trigger_price", "REAL")
        self._ensure_column("candidates", "horizon_min", "INTEGER")
        self._ensure_column("candidates", "target_pct", "REAL")
        self._ensure_column("candidates", "max_dd_pct", "REAL")
        self._ensure_column("candidates", "raw_json", "TEXT")

        self._migrate_labels_table(self._default_horizon_min())
        self._create_labels_indexes("labels")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_candidates_ts ON candidates(ts_ms)")
        self.conn.commit()

    def upsert_candidate(
        self,
        *,
        candidate_id: str,
        ts_ms: int,
        symbol: str,
        direction: str,
        score: float,
        features: dict[str, Any],
        trigger_price: float | None = None,
        horizon_min: int | None = None,
        target_pct: float | None = None,
        max_dd_pct: float | None = None,
        raw_json: str | None = None,
    ) -> None:
        ts_ms = int(ts_ms)
        observed_ts_utc = iso_utc_from_ms(ts_ms)
        features_payload = json.dumps(features, separators=(",", ":"), sort_keys=True)
        raw_payload = raw_json or "{}"
        with self.lock:
            self.conn.execute(
                """
                INSERT INTO candidates(
                    candidate_id, ts_ms, observed_ts_utc, symbol, direction, score,
                    trigger_price, horizon_min, target_pct, max_dd_pct, features_json, raw_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(candidate_id) DO UPDATE SET
                  ts_ms=excluded.ts_ms,
                  observed_ts_utc=excluded.observed_ts_utc,
                  symbol=excluded.symbol,
                  direction=excluded.direction,
                  score=excluded.score,
                  trigger_price=excluded.trigger_price,
                  horizon_min=excluded.horizon_min,
                  target_pct=excluded.target_pct,
                  max_dd_pct=excluded.max_dd_pct,
                  features_json=excluded.features_json,
                  raw_json=excluded.raw_json
                """,
                (
                    candidate_id,
                    ts_ms,
                    observed_ts_utc,
                    symbol.upper(),
                    direction.upper(),
                    float(score),
                    float(trigger_price) if trigger_price is not None else None,
                    int(horizon_min) if horizon_min is not None else None,
                    float(target_pct) if target_pct is not None else None,
                    float(max_dd_pct) if max_dd_pct is not None else None,
                    features_payload,
                    raw_payload,
                ),
            )
            self.conn.commit()

    def upsert_label(
        self,
        *,
        candidate_id: str,
        label: int | None,
        reason: str | None,
        entry_ref_price: float | None,
        max_up_pct: float | None,
        max_dd_pct: float | None,
        horizon_min: int,
        mfe_pct: float | None = None,
        mae_pct: float | None = None,
        computed_ts_ms: int | None = None,
        labeled_ts_utc: str | None = None,
    ) -> None:
        now_ms = int(computed_ts_ms) if computed_ts_ms is not None else utc_ms()
        labeled_ts_utc = labeled_ts_utc or iso_utc_from_ms(now_ms)
        strong_pump = int(label) if label is not None else None
        effective_mfe = max_up_pct if mfe_pct is None else mfe_pct
        effective_mae = max_dd_pct if mae_pct is None else mae_pct
        with self.lock:
            self.conn.execute(
                """
                INSERT INTO labels(
                    candidate_id, horizon_min, mfe_pct, mae_pct, strong_pump, computed_ts_ms,
                    label, reason, entry_ref_price, max_up_pct, max_dd_pct, labeled_ts_utc
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(candidate_id, horizon_min) DO UPDATE SET
                  mfe_pct=CASE
                    WHEN excluded.computed_ts_ms >= labels.computed_ts_ms THEN excluded.mfe_pct
                    ELSE labels.mfe_pct
                  END,
                  mae_pct=CASE
                    WHEN excluded.computed_ts_ms >= labels.computed_ts_ms THEN excluded.mae_pct
                    ELSE labels.mae_pct
                  END,
                  strong_pump=CASE
                    WHEN excluded.computed_ts_ms >= labels.computed_ts_ms THEN COALESCE(excluded.strong_pump, labels.strong_pump)
                    ELSE labels.strong_pump
                  END,
                  label=CASE
                    WHEN excluded.computed_ts_ms >= labels.computed_ts_ms THEN COALESCE(excluded.label, labels.label)
                    ELSE labels.label
                  END,
                  reason=CASE
                    WHEN excluded.computed_ts_ms >= labels.computed_ts_ms THEN COALESCE(excluded.reason, labels.reason)
                    ELSE labels.reason
                  END,
                  entry_ref_price=CASE
                    WHEN excluded.computed_ts_ms >= labels.computed_ts_ms THEN excluded.entry_ref_price
                    ELSE labels.entry_ref_price
                  END,
                  max_up_pct=CASE
                    WHEN excluded.computed_ts_ms >= labels.computed_ts_ms THEN excluded.max_up_pct
                    ELSE labels.max_up_pct
                  END,
                  max_dd_pct=CASE
                    WHEN excluded.computed_ts_ms >= labels.computed_ts_ms THEN excluded.max_dd_pct
                    ELSE labels.max_dd_pct
                  END,
                  labeled_ts_utc=CASE
                    WHEN excluded.computed_ts_ms >= labels.computed_ts_ms THEN COALESCE(excluded.labeled_ts_utc, labels.labeled_ts_utc)
                    ELSE labels.labeled_ts_utc
                  END,
                  computed_ts_ms=MAX(labels.computed_ts_ms, excluded.computed_ts_ms)
                """,
                (
                    candidate_id,
                    int(horizon_min),
                    float(effective_mfe) if effective_mfe is not None else None,
                    float(effective_mae) if effective_mae is not None else None,
                    strong_pump,
                    now_ms,
                    int(label) if label is not None else None,
                    reason,
                    float(entry_ref_price) if entry_ref_price is not None else None,
                    float(max_up_pct) if max_up_pct is not None else None,
                    float(max_dd_pct) if max_dd_pct is not None else None,
                    labeled_ts_utc,
                ),
            )
            self.conn.commit()

    def pending_label_rows(
        self,
        *,
        horizon_min: int,
        cutoff_ts_ms: int,
        limit: int = 500,
        lookback_ms: int | None = None,
    ) -> list[dict[str, Any]]:
        params: list[Any] = [int(cutoff_ts_ms), int(horizon_min), int(horizon_min), int(horizon_min)]
        where = (
            "WHERE l.label IS NULL AND l.strong_pump IS NULL "
            "AND (l.max_up_pct IS NULL OR l.max_dd_pct IS NULL) "
            "AND c.ts_ms <= ? AND l.horizon_min = ? AND COALESCE(c.horizon_min, ?) = ?"
        )
        if lookback_ms is not None and lookback_ms > 0:
            where += " AND c.ts_ms >= ?"
            params.append(int(cutoff_ts_ms - lookback_ms))
        params.append(int(limit))

        with self.lock:
            cur = self.conn.execute(
                f"""
                SELECT
                  c.candidate_id,
                  c.ts_ms,
                  c.symbol,
                  c.direction,
                  c.score,
                  c.trigger_price,
                  c.horizon_min,
                  c.target_pct,
                  c.max_dd_pct,
                  c.features_json,
                  c.raw_json,
                  l.reason AS label_reason,
                  l.computed_ts_ms AS label_computed_ts_ms,
                  l.max_up_pct AS label_max_up_pct,
                  l.max_dd_pct AS label_max_dd_pct
                FROM labels l
                INNER JOIN candidates c
                  ON c.candidate_id = l.candidate_id
                {where}
                ORDER BY c.ts_ms ASC
                LIMIT ?
                """,
                params,
            )
            rows = cur.fetchall()

        out: list[dict[str, Any]] = []
        for row in rows:
            try:
                features = json.loads(row["features_json"]) if row["features_json"] else {}
            except Exception:
                features = {}
            out.append(
                {
                    "candidate_id": str(row["candidate_id"]),
                    "ts_ms": int(row["ts_ms"]),
                    "symbol": str(row["symbol"]),
                    "direction": str(row["direction"]),
                    "score": float(row["score"]),
                    "trigger_price": float(row["trigger_price"] or 0.0),
                    "horizon_min": int(row["horizon_min"]) if row["horizon_min"] is not None else int(horizon_min),
                    "target_pct": float(row["target_pct"]) if row["target_pct"] is not None else None,
                    "max_dd_pct": float(row["max_dd_pct"]) if row["max_dd_pct"] is not None else None,
                    "features": features,
                    "raw_json": str(row["raw_json"] or "{}"),
                    "label_reason": None if row["label_reason"] is None else str(row["label_reason"]),
                    "label_computed_ts_ms": None
                    if row["label_computed_ts_ms"] is None
                    else int(row["label_computed_ts_ms"]),
                    "label_max_up_pct": None if row["label_max_up_pct"] is None else float(row["label_max_up_pct"]),
                    "label_max_dd_pct": None if row["label_max_dd_pct"] is None else float(row["label_max_dd_pct"]),
                }
            )
        return out

    def insert_inference(
        self,
        *,
        infer_id: str,
        candidate_id: str,
        model_version: str,
        pump_prob: float,
        decision: str,
        ts_ms: int | None = None,
    ) -> None:
        with self.lock:
            self.conn.execute(
                """
                INSERT INTO inferences(infer_id, candidate_id, model_version, pump_prob, decision, ts_ms)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    infer_id,
                    candidate_id,
                    model_version,
                    float(pump_prob),
                    decision,
                    int(ts_ms or utc_ms()),
                ),
            )
            self.conn.commit()

    def insert_model(
        self,
        *,
        model_version: str,
        created_ts_ms: int,
        metrics: dict[str, Any],
        path: str,
    ) -> None:
        payload = json.dumps(metrics, separators=(",", ":"), sort_keys=True)
        run_id = str(uuid.uuid4())
        created_ts_ms = int(created_ts_ms)
        trained_ts_utc = iso_utc_from_ms(created_ts_ms)
        n_samples = int(metrics.get("samples", metrics.get("train_samples", 0)) or 0)
        pos_rate = float(metrics.get("pos_rate", 0.0) or 0.0)
        with self.lock:
            self.conn.execute(
                """
                INSERT INTO models(model_version, created_ts_ms, metrics_json, path)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(model_version) DO UPDATE SET
                  created_ts_ms=excluded.created_ts_ms,
                  metrics_json=excluded.metrics_json,
                  path=excluded.path
                """,
                (model_version, created_ts_ms, payload, path),
            )
            self.conn.execute(
                """
                INSERT INTO training_runs(run_id, model_version, trained_ts_utc, n_samples, pos_rate, metrics_json, model_path)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (run_id, model_version, trained_ts_utc, n_samples, pos_rate, payload, path),
            )
            self.conn.commit()

    def unlabeled_candidates_older_than(
        self,
        cutoff_ts_ms: int,
        limit: int = 500,
        *,
        horizon_min: int = 0,
        include_pending: bool = True,
        lookback_ms: int | None = None,
    ) -> list[dict[str, Any]]:
        params: list[Any] = [int(horizon_min), int(cutoff_ts_ms), int(horizon_min), int(horizon_min)]
        if include_pending:
            label_where = (
                "(l.candidate_id IS NULL OR "
                "(l.label IS NULL AND l.strong_pump IS NULL AND (l.max_up_pct IS NULL OR l.max_dd_pct IS NULL)))"
            )
        else:
            label_where = "l.candidate_id IS NULL"
        where = f"WHERE {label_where} AND c.ts_ms <= ? AND COALESCE(c.horizon_min, ?) = ?"
        if lookback_ms is not None and lookback_ms > 0:
            where += " AND c.ts_ms >= ?"
            params.append(int(cutoff_ts_ms - lookback_ms))
        params.append(int(limit))

        with self.lock:
            cur = self.conn.execute(
                f"""
                SELECT
                  c.candidate_id,
                  c.ts_ms,
                  c.symbol,
                  c.direction,
                  c.score,
                  c.trigger_price,
                  c.horizon_min,
                  c.target_pct,
                  c.max_dd_pct,
                  c.features_json,
                  c.raw_json
                FROM candidates c
                LEFT JOIN labels l
                  ON l.candidate_id = c.candidate_id
                 AND l.horizon_min = ?
                {where}
                ORDER BY c.ts_ms ASC
                LIMIT ?
                """,
                params,
            )
            rows = cur.fetchall()

        out: list[dict[str, Any]] = []
        for row in rows:
            try:
                features = json.loads(row["features_json"]) if row["features_json"] else {}
            except Exception:
                features = {}
            out.append(
                {
                    "candidate_id": row["candidate_id"],
                    "ts_ms": int(row["ts_ms"]),
                    "symbol": str(row["symbol"]),
                    "direction": str(row["direction"]),
                    "score": float(row["score"]),
                    "trigger_price": float(row["trigger_price"] or 0.0),
                    "horizon_min": int(row["horizon_min"]) if row["horizon_min"] is not None else int(horizon_min),
                    "target_pct": float(row["target_pct"]) if row["target_pct"] is not None else None,
                    "max_dd_pct": float(row["max_dd_pct"]) if row["max_dd_pct"] is not None else None,
                    "features": features,
                    "raw_json": str(row["raw_json"] or "{}"),
                }
            )
        return out

    def get_label_counts(self, *, horizon_min: int | None = None) -> dict[str, int]:
        horizon_clause = ""
        params: list[Any] = []
        if horizon_min is not None:
            horizon_clause = "WHERE horizon_min = ?"
            params.append(int(horizon_min))
        with self.lock:
            row = self.conn.execute(
                f"""
                SELECT
                  COUNT(1) AS total,
                  SUM(CASE WHEN label = 1 THEN 1 ELSE 0 END) AS pos_label_count,
                  SUM(CASE WHEN label = 0 THEN 1 ELSE 0 END) AS neg_label_count,
                  SUM(CASE WHEN strong_pump = 1 THEN 1 ELSE 0 END) AS strong_pump_pos_count,
                  SUM(
                    CASE
                      WHEN label IS NULL AND (reason IS NULL OR TRIM(reason) = '')
                      THEN 1 ELSE 0
                    END
                  ) AS pending_count,
                  SUM(
                    CASE
                      WHEN label IN (0,1)
                        OR (reason IS NOT NULL AND TRIM(reason) != '' AND max_up_pct IS NOT NULL AND max_dd_pct IS NOT NULL)
                      THEN 1 ELSE 0
                    END
                  ) AS computed_count,
                  SUM(
                    CASE
                      WHEN label IS NULL AND LOWER(COALESCE(reason, '')) LIKE 'ambiguous%'
                      THEN 1 ELSE 0
                    END
                  ) AS ambiguous_count,
                  SUM(
                    CASE
                      WHEN label IS NULL AND LOWER(COALESCE(reason, '')) = 'insufficient_bars'
                      THEN 1 ELSE 0
                    END
                  ) AS insufficient_bars_count
                FROM labels
                {horizon_clause}
                """,
                params,
            ).fetchone()
        if row is None:
            return {
                "total": 0,
                "pos_label_count": 0,
                "neg_label_count": 0,
                "strong_pump_pos_count": 0,
                "pending_count": 0,
                "computed_count": 0,
                "ambiguous_count": 0,
                "insufficient_bars_count": 0,
            }
        return {
            "total": int(row["total"] or 0),
            "pos_label_count": int(row["pos_label_count"] or 0),
            "neg_label_count": int(row["neg_label_count"] or 0),
            "strong_pump_pos_count": int(row["strong_pump_pos_count"] or 0),
            "pending_count": int(row["pending_count"] or 0),
            "computed_count": int(row["computed_count"] or 0),
            "ambiguous_count": int(row["ambiguous_count"] or 0),
            "insufficient_bars_count": int(row["insufficient_bars_count"] or 0),
        }

    def label_counts(self, *, horizon_min: int | None = None) -> dict[str, int]:
        # Backward-compatible alias with legacy key names.
        counts = self.get_label_counts(horizon_min=horizon_min)
        return {
            "total": int(counts.get("total", 0) or 0),
            "pos_count": int(counts.get("pos_label_count", 0) or 0),
            "neg_count": int(counts.get("neg_label_count", 0) or 0),
            "pos_label_count": int(counts.get("pos_label_count", 0) or 0),
            "neg_label_count": int(counts.get("neg_label_count", 0) or 0),
            "strong_pump_pos_count": int(counts.get("strong_pump_pos_count", 0) or 0),
            "pending_count": int(counts.get("pending_count", 0) or 0),
            "computed_count": int(counts.get("computed_count", 0) or 0),
            "ambiguous_count": int(counts.get("ambiguous_count", 0) or 0),
            "insufficient_bars_count": int(counts.get("insufficient_bars_count", 0) or 0),
        }

    def training_rows(self, limit: int = 200_000, *, horizon_min: int = 0) -> list[dict[str, Any]]:
        with self.lock:
            cur = self.conn.execute(
                """
                SELECT
                  c.candidate_id,
                  c.ts_ms,
                  c.symbol,
                  c.direction,
                  c.score,
                  c.features_json,
                  l.label AS y
                FROM candidates c
                INNER JOIN labels l
                  ON l.candidate_id = c.candidate_id
                 AND l.horizon_min = ?
                WHERE COALESCE(c.horizon_min, ?) = ?
                  AND l.label IN (0, 1)
                ORDER BY c.ts_ms ASC
                LIMIT ?
                """,
                (int(horizon_min), int(horizon_min), int(horizon_min), int(limit)),
            )
            rows = cur.fetchall()

        out: list[dict[str, Any]] = []
        for row in rows:
            try:
                features = json.loads(row["features_json"]) if row["features_json"] else {}
            except Exception:
                features = {}
            y = row["y"]
            if y is None:
                continue
            out.append(
                {
                    "candidate_id": row["candidate_id"],
                    "ts_ms": int(row["ts_ms"]),
                    "symbol": str(row["symbol"]),
                    "direction": str(row["direction"]),
                    "score": float(row["score"]),
                    "features": features,
                    "label": int(y),
                }
            )
        return out

    def count_labels_since(self, since_ts_ms: int, *, horizon_min: int | None = None) -> int:
        with self.lock:
            if horizon_min is None:
                cur = self.conn.execute(
                    """
                    SELECT COUNT(1) AS n
                    FROM labels
                    WHERE computed_ts_ms >= ?
                      AND label IN (0,1)
                    """,
                    (int(since_ts_ms),),
                )
            else:
                cur = self.conn.execute(
                    """
                    SELECT COUNT(1) AS n
                    FROM labels
                    WHERE computed_ts_ms >= ?
                      AND horizon_min = ?
                      AND label IN (0,1)
                    """,
                    (int(since_ts_ms), int(horizon_min)),
                )
            row = cur.fetchone()
        return int(row["n"] if row is not None else 0)
