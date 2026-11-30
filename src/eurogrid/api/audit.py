"""Audit log JSON Lines untuk aksi sensitif API (F-16)."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def audit_path() -> Path:
    """Lokasi berkas audit, mengikuti ``EUROGRID_DATA_DIR``."""
    base = Path(os.getenv("EUROGRID_DATA_DIR", "data")).expanduser()
    return base / "audit" / "api.jsonl"


def record(event: str, **fields: Any) -> None:
    """Tambahkan satu baris audit. Kegagalan menulis tidak menggagalkan request."""
    path = audit_path()
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        **fields,
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")
    except OSError:
        # Audit tidak boleh menjatuhkan layanan; kesalahan terbaca dari log proses.
        pass


def read_events(limit: int = 50) -> list[dict[str, Any]]:
    """Baca ``limit`` baris audit terakhir."""
    path = audit_path()
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    events: list[dict[str, Any]] = []
    for line in lines[-max(1, limit) :]:
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events
