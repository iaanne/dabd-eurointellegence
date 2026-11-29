from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from eurogrid.streaming.common.state import EventState

T0 = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


def test_dedup_bertahan_setelah_dibuka_ulang(tmp_path: Path) -> None:
    path = tmp_path / "state.sqlite"

    with EventState(path) as state:
        assert not state.is_duplicate("event-1")
        state.mark_seen("event-1", T0)

    with EventState(path) as state:
        assert state.is_duplicate("event-1")


def test_mark_seen_many_mengabaikan_id_kosong(tmp_path: Path) -> None:
    with EventState(tmp_path / "state.sqlite") as state:
        state.mark_seen_many([("a", T0), ("", T0), ("b", T0)])

        assert state.is_duplicate("a")
        assert state.is_duplicate("b")
        assert not state.is_duplicate("")


def test_watermark_hanya_maju(tmp_path: Path) -> None:
    with EventState(tmp_path / "state.sqlite") as state:
        assert state.watermark("topik") is None

        state.advance_watermark("topik", T0)
        assert state.watermark("topik") == T0

        state.advance_watermark("topik", T0 - timedelta(minutes=30))
        assert state.watermark("topik") == T0

        newer = T0 + timedelta(minutes=30)
        state.advance_watermark("topik", newer)
        assert state.watermark("topik") == newer


def test_prune_menghapus_hanya_yang_lama(tmp_path: Path) -> None:
    with EventState(tmp_path / "state.sqlite") as state:
        state.mark_seen("lama", T0 - timedelta(days=10))
        state.mark_seen("baru", T0)

        removed = state.prune(T0 - timedelta(days=7))

        assert removed == 1
        assert not state.is_duplicate("lama")
        assert state.is_duplicate("baru")
