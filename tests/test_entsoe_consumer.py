from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pyarrow.parquet as pq

from eurogrid.streaming.common.state import EventState
from eurogrid.streaming.consumers.entsoe_consumer import (
    classify,
    deserialize_message,
    flush_and_commit,
    flush_batch,
    invalid_reason,
    send_to_dlq,
    to_arrow_row,
)

TOPIC = "entsoe.actual_load"
T0 = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


def record(**overrides) -> dict:
    base = {
        "event_id": "event-1",
        "source": "entsoe",
        "dataset": "actual_load",
        "country_code": "DE_LU",
        "event_time": "2026-11-29T12:00:00Z",
        "ingestion_time": "2026-11-29T12:01:00Z",
        "value": 50000.0,
        "unit": "MW",
        "metadata": {"bidding_zone": "10Y1001A1001A82H"},
    }
    base.update(overrides)
    return base


def test_deserialize_payload_valid() -> None:
    parsed = deserialize_message(b'{"event_id": "x", "value": 1}')

    assert parsed["event_id"] == "x"


def test_deserialize_payload_rusak_menjadi_penanda() -> None:
    parsed = deserialize_message(b"bukan json")

    assert parsed["_decode_error"]
    assert parsed["_raw"] == "bukan json"


def test_invalid_reason_menjelaskan_penyebab() -> None:
    assert invalid_reason(record()) is None
    assert invalid_reason(record(country_code="FR")) == "invalid_country"
    assert invalid_reason(record(event_time="kemarin")) == "invalid_event_time"
    assert invalid_reason(record(unit="")) == "missing_unit"
    assert invalid_reason({"_decode_error": "json rusak"}) == "malformed_json"


def test_classify_dlq_untuk_record_rusak(tmp_path: Path) -> None:
    with EventState(tmp_path / "state.sqlite") as state:
        assert classify(record(country_code="XX"), state, TOPIC) == "dlq"
        assert classify({"_decode_error": "rusak"}, state, TOPIC) == "dlq"


def test_classify_duplikat_dari_state_dan_batch(tmp_path: Path) -> None:
    with EventState(tmp_path / "state.sqlite") as state:
        state.mark_seen("event-1", T0)
        assert classify(record(), state, TOPIC) == "duplicate"

        assert (
            classify(record(event_id="event-2"), state, TOPIC, batch_ids={"event-2"})
            == "duplicate"
        )


def test_classify_event_terlambat_dan_batas_toleransi(tmp_path: Path) -> None:
    with EventState(tmp_path / "state.sqlite") as state:
        state.advance_watermark(TOPIC, T0)

        terlambat = record(
            event_id="lambat", event_time="2026-11-29T11:40:00Z"
        )
        batas = record(event_id="batas", event_time="2026-11-29T11:45:00Z")
        tepat = record(event_id="tepat", event_time="2026-11-29T12:00:00Z")

        assert classify(terlambat, state, TOPIC) == "late"
        assert classify(batas, state, TOPIC) == "ok"
        assert classify(tepat, state, TOPIC) == "ok"


def test_classify_memakai_watermark_dalam_batch(tmp_path: Path) -> None:
    with EventState(tmp_path / "state.sqlite") as state:
        lambat = record(event_id="x", event_time="2026-11-29T11:40:00Z")

        assert classify(lambat, state, TOPIC, watermark=T0) == "late"


def test_to_arrow_row_menandai_event_terlambat() -> None:
    row = to_arrow_row(record(), late=True)

    assert ("late", "true") in row["metadata"]
    assert row["event_time"] == T0


def test_flush_batch_menulis_partisi(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "eurogrid.streaming.consumers.entsoe_consumer.BRONZE_PATH", tmp_path
    )
    rows = [to_arrow_row(record()), to_arrow_row(record(event_id="event-2"))]

    flush_batch(rows)

    files = list((tmp_path / "country_code=DE_LU").glob("*.parquet"))
    assert len(files) == 1
    table = pq.read_table(files[0])
    assert table.num_rows == 2
    assert not list((tmp_path / "country_code=DE_LU").glob("*.tmp"))


def test_send_to_dlq_membawa_alasan() -> None:
    producer = MagicMock()

    send_to_dlq(producer, "eurogrid.events.dlq", record(unit=""), "missing_unit")

    args, kwargs = producer.send.call_args
    assert args[0] == "eurogrid.events.dlq"
    assert kwargs["key"] == "event-1"
    assert kwargs["value"]["reason"] == "missing_unit"
    assert kwargs["value"]["record"]["event_id"] == "event-1"


def test_flush_and_commit_menulis_lalu_commit(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        "eurogrid.streaming.consumers.entsoe_consumer.BRONZE_PATH", tmp_path
    )
    # Retensi dedup diperbesar agar event uji bertanggal tetap tidak ikut terhapus
    # oleh prune. Tanpa ini, tes gagal begitu tanggal nyata melewati event_time.
    monkeypatch.setattr(
        "eurogrid.streaming.consumers.entsoe_consumer.DEDUP_RETENTION",
        timedelta(days=3650),
    )
    consumer = MagicMock()
    state = EventState(tmp_path / "state.sqlite")

    try:
        batch = [to_arrow_row(record())]
        flush_and_commit(consumer, state, TOPIC, batch)

        assert consumer.commit.call_count == 1
        assert state.is_duplicate("event-1")
        assert state.watermark(TOPIC) == T0
        assert list((tmp_path / "country_code=DE_LU").glob("*.parquet"))
    finally:
        state.close()
