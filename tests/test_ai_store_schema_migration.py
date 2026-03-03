import sqlite3
from pathlib import Path

from ai_store import PumpAIStore


def _create_old_labels_schema(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            CREATE TABLE labels (
                candidate_id TEXT PRIMARY KEY,
                strong_pump INTEGER,
                computed_ts_ms INTEGER,
                label INTEGER,
                reason TEXT
            )
            """
        )
        conn.execute(
            """
            INSERT INTO labels(candidate_id, strong_pump, computed_ts_ms, label, reason)
            VALUES ('legacy-candidate', 1, 1700000000000, NULL, 'legacy_row')
            """
        )
        conn.commit()
    finally:
        conn.close()


def test_labels_table_migrates_to_composite_pk(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "pump_ai.sqlite"
    _create_old_labels_schema(db_path)
    monkeypatch.setenv("AI_PUMP_HORIZON_MIN", "13")

    store = PumpAIStore(str(db_path))
    try:
        info = store.conn.execute("PRAGMA table_info(labels)").fetchall()
        pk = {str(row["name"]): int(row["pk"]) for row in info}
        assert pk.get("candidate_id") == 1
        assert pk.get("horizon_min") == 2

        migrated = store.conn.execute(
            """
            SELECT candidate_id, horizon_min, strong_pump, reason
            FROM labels
            WHERE candidate_id = 'legacy-candidate'
            """
        ).fetchone()
        assert migrated is not None
        assert int(migrated["horizon_min"]) == 13
        assert int(migrated["strong_pump"]) == 1
        assert str(migrated["reason"]) == "legacy_row"

        # Same candidate_id with a different horizon should coexist.
        store.upsert_label(
            candidate_id="legacy-candidate",
            label=0,
            reason="new_horizon",
            entry_ref_price=50000.0,
            max_up_pct=0.2,
            max_dd_pct=-1.2,
            horizon_min=21,
        )
        count_row = store.conn.execute(
            "SELECT COUNT(1) AS n FROM labels WHERE candidate_id = 'legacy-candidate'"
        ).fetchone()
        assert count_row is not None
        assert int(count_row["n"]) == 2
    finally:
        store.close()


def test_manual_label_is_preserved_when_incoming_label_is_null(tmp_path: Path) -> None:
    db_path = tmp_path / "pump_ai.sqlite"
    store = PumpAIStore(str(db_path))
    try:
        store.upsert_label(
            candidate_id="manual-1",
            label=1,
            reason="manual_override",
            entry_ref_price=50000.0,
            max_up_pct=3.2,
            max_dd_pct=-0.5,
            horizon_min=10,
        )
        store.upsert_label(
            candidate_id="manual-1",
            label=None,
            reason=None,
            entry_ref_price=50100.0,
            max_up_pct=2.8,
            max_dd_pct=-0.6,
            horizon_min=10,
        )
        row = store.conn.execute(
            """
            SELECT label, strong_pump, reason
            FROM labels
            WHERE candidate_id='manual-1' AND horizon_min=10
            """
        ).fetchone()
        assert row is not None
        assert int(row["label"]) == 1
        assert int(row["strong_pump"]) == 1
        assert str(row["reason"]) == "manual_override"
    finally:
        store.close()
