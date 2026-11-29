"""State persisten consumer: dedup event dan watermark per topik.

State disimpan di SQLite agar bertahan saat consumer restart. Satu basis data
dipakai untuk satu topik dan satu consumer group.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

_SCHEMA = """
CREATE TABLE IF NOT EXISTS seen_events (
    event_id TEXT PRIMARY KEY,
    event_time TEXT NOT NULL,
    seen_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS stream_state (
    topic TEXT PRIMARY KEY,
    max_event_time TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _parse(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return _utc(datetime.fromisoformat(value))
    except ValueError:
        return None


class EventState:
    """Dedup dan watermark yang tersimpan di berkas SQLite."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.executescript(_SCHEMA)
        self._db.commit()

    def __enter__(self) -> "EventState":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        self._db.close()

    def is_duplicate(self, event_id: str) -> bool:
        if not event_id:
            return False
        row = self._db.execute(
            "SELECT 1 FROM seen_events WHERE event_id = ?", (event_id,)
        ).fetchone()
        return row is not None

    def mark_seen(self, event_id: str, event_time: datetime) -> None:
        if not event_id:
            return
        self._db.execute(
            "INSERT OR IGNORE INTO seen_events (event_id, event_time, seen_at) "
            "VALUES (?, ?, ?)",
            (
                event_id,
                _utc(event_time).isoformat(),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        self._db.commit()

    def mark_seen_many(self, events: Iterable[tuple[str, datetime]]) -> None:
        rows = [
            (
                event_id,
                _utc(event_time).isoformat(),
                datetime.now(timezone.utc).isoformat(),
            )
            for event_id, event_time in events
            if event_id
        ]
        if rows:
            self._db.executemany(
                "INSERT OR IGNORE INTO seen_events (event_id, event_time, seen_at) "
                "VALUES (?, ?, ?)",
                rows,
            )
            self._db.commit()

    def watermark(self, topic: str) -> datetime | None:
        row = self._db.execute(
            "SELECT max_event_time FROM stream_state WHERE topic = ?", (topic,)
        ).fetchone()
        return _parse(row[0]) if row else None

    def advance_watermark(self, topic: str, event_time: datetime) -> None:
        event_time = _utc(event_time)
        current = self.watermark(topic)
        if current is not None and event_time <= current:
            return
        self._db.execute(
            "INSERT OR REPLACE INTO stream_state "
            "(topic, max_event_time, updated_at) VALUES (?, ?, ?)",
            (
                topic,
                event_time.isoformat(),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        self._db.commit()

    def prune(self, before: datetime) -> int:
        """Hapus catatan dedup yang lebih tua dari ``before``."""
        cursor = self._db.execute(
            "DELETE FROM seen_events WHERE event_time < ?",
            (_utc(before).isoformat(),),
        )
        self._db.commit()
        return cursor.rowcount
