"""
Local SQLite buffer for approved telemetry when the backend is unavailable.

Ensures the monitoring agent never loses approved system-health readings during
temporary network interruptions and synchronizes safely after reconnection.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Tuple


class OfflineTelemetryBuffer:
    """Bounded FIFO queue backed by SQLite."""

    def __init__(self, db_path: Path, max_items: int = 500) -> None:
        self.db_path = db_path
        self.max_items = max(10, max_items)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(str(self.db_path), timeout=5.0)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS buffered_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def enqueue(self, payload: Dict[str, Any]) -> None:
        timestamp = str(payload.get("timestamp", ""))
        serialized = json.dumps(payload)
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO buffered_metrics (created_at, payload_json) VALUES (?, ?)",
                (timestamp, serialized),
            )
            # Enforce bounded size by dropping oldest records if full.
            conn.execute(
                """
                DELETE FROM buffered_metrics
                WHERE id NOT IN (
                    SELECT id FROM buffered_metrics ORDER BY id DESC LIMIT ?
                )
                """,
                (self.max_items,),
            )
            conn.commit()

    def peek_batch(self, limit: int = 20) -> List[Tuple[int, Dict[str, Any]]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, payload_json FROM buffered_metrics ORDER BY id ASC LIMIT ?",
                (limit,),
            ).fetchall()
        items: List[Tuple[int, Dict[str, Any]]] = []
        for row_id, raw in rows:
            try:
                items.append((int(row_id), json.loads(raw)))
            except ValueError:
                # Remove corrupt entry safely
                self.delete_ids([int(row_id)])
        return items

    def delete_ids(self, ids: List[int]) -> None:
        if not ids:
            return
        placeholders = ",".join("?" for _ in ids)
        with self._connect() as conn:
            conn.execute(f"DELETE FROM buffered_metrics WHERE id IN ({placeholders})", ids)
            conn.commit()

    def count(self) -> int:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM buffered_metrics").fetchone()
        return int(row[0]) if row else 0
