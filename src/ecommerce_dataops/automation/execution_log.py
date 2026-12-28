"""SQLite execution journal and event outbox (at-least-once replay semantics)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class ExecutionLog:
    def __init__(self, db_path: str | Path):
        self.path = Path(db_path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS automation_executions (
                    execution_id TEXT PRIMARY KEY, workflow TEXT NOT NULL,
                    run_id TEXT, started_at TEXT NOT NULL, completed_at TEXT,
                    status TEXT NOT NULL, error_code TEXT
                );
                CREATE TABLE IF NOT EXISTS event_outbox (
                    event_id TEXT PRIMARY KEY, event_type TEXT NOT NULL,
                    execution_id TEXT NOT NULL, run_id TEXT, payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL,
                    error_code TEXT, status_code INTEGER
                );
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    def start(self, execution_id: str, workflow: str, run_id: str | None = None) -> None:
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO automation_executions VALUES (?,?,?,?,?,?,?)",
                       (execution_id, workflow, run_id, _now(), None, "running", None))

    def finish(self, execution_id: str, status: str, error_code: str | None = None) -> None:
        with self.connect() as db:
            db.execute("UPDATE automation_executions SET completed_at=?,status=?,error_code=? WHERE execution_id=?",
                       (_now(), status, error_code, execution_id))

    def enqueue(self, event: Any) -> bool:
        """Persist before delivery; returns False for a previously seen event_id."""
        payload = event.to_json()
        with self.connect() as db:
            cursor = db.execute("INSERT OR IGNORE INTO event_outbox VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                                (event.event_id, event.event_type, event.execution_id, event.run_id, payload,
                                 _now(), _now(), 0, "pending", None, None))
            return cursor.rowcount == 1

    def pending(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute("SELECT * FROM event_outbox WHERE status IN ('pending','retry') ORDER BY created_at,event_id LIMIT ?", (max(1, min(int(limit), 500)),)).fetchall()
        return [dict(row) for row in rows]

    def record_attempt(self, event_id: str, *, status: str, attempts: int,
                       error_code: str | None = None, status_code: int | None = None) -> None:
        with self.connect() as db:
            db.execute("UPDATE event_outbox SET updated_at=?,attempts=?,status=?,error_code=?,status_code=? WHERE event_id=?",
                       (_now(), attempts, status, error_code, status_code, event_id))

    def get(self, event_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM event_outbox WHERE event_id=?", (event_id,)).fetchone()
        return dict(row) if row else None
