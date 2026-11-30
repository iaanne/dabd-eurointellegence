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


def audit_max_bytes() -> int:
    """Batas ukuran berkas audit sebelum dirotasi (bawaan 5 MB)."""
    raw = os.getenv("API_AUDIT_MAX_BYTES", "5000000").strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return 5_000_000


def audit_backup_count() -> int:
    """Jumlah arsip rotasi audit yang disimpan (bawaan 5)."""
    raw = os.getenv("API_AUDIT_BACKUPS", "5").strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 5


def _rotate_if_needed(path: Path) -> None:
    max_bytes = audit_max_bytes()
    if max_bytes <= 0 or not path.exists():
        return
    if path.stat().st_size < max_bytes:
        return

    backups = audit_backup_count()
    for idx in range(backups, 1, -1):
        src = path.with_name(f"{path.name}.{idx - 1}")
        dst = path.with_name(f"{path.name}.{idx}")
        if src.exists():
            src.replace(dst)
    path.replace(path.with_name(f"{path.name}.1"))


def record(event: str, **fields: Any) -> None:
    """Tambahkan satu baris audit dengan rotasi otomatis. Kegagalan menulis tidak menggagalkan request."""
    path = audit_path()
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        **fields,
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        _rotate_if_needed(path)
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
