from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from eurogrid.streaming.sink import (
    BRONZE_SCHEMA,
    load_parquet,
    to_bronze_frame,
    to_silver_input,
)

T0 = datetime(2026, 11, 16, 10, 0, tzinfo=timezone.utc)

SCHEMA = pa.schema(
    [
        pa.field("event_id", pa.string()),
        pa.field("source", pa.string()),
        pa.field("dataset", pa.string()),
        pa.field("country_code", pa.string()),
        pa.field("event_time", pa.timestamp("us", tz="UTC")),
        pa.field("ingestion_time", pa.timestamp("us", tz="UTC")),
        pa.field("value", pa.float64()),
        pa.field("unit", pa.string()),
        pa.field("metadata", pa.map_(pa.string(), pa.string())),
    ]
)


def row(
    *,
    event_id: str = "e1",
    country_code: str = "DE_LU",
    event_time: datetime = T0,
    ingestion_time: datetime = T0,
    value: float | None = 50000.0,
    metadata: list[tuple[str, str]] | None = None,
) -> dict:
    return {
        "event_id": event_id,
        "source": "entsoe",
        "dataset": "actual_load",
        "country_code": country_code,
        "event_time": event_time,
        "ingestion_time": ingestion_time,
        "value": value,
        "unit": "MAW",
        "metadata": metadata
        if metadata is not None
        else [("bidding_zone", "10Y1001A1001A82H"), ("series_id", "1")],
    }


def write_partition(root: Path, rows: list[dict], name: str = "part-1.parquet") -> Path:
    partition = root / "country_code=DE_LU"
    partition.mkdir(parents=True, exist_ok=True)
    path = partition / name
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), path)
    return path


def test_load_parquet_melewati_berkas_kosong(tmp_path: Path) -> None:
    write_partition(tmp_path, [row()])
    (tmp_path / "country_code=DE_LU" / "part-kosong.parquet").write_bytes(b"")

    frame, gagal = load_parquet(tmp_path)

    assert len(frame) == 1
    assert gagal == 0


def test_load_parquet_melewati_berkas_rusak(tmp_path: Path) -> None:
    write_partition(tmp_path, [row()])
    (tmp_path / "country_code=DE_LU" / "part-rusak.parquet").write_bytes(b"bukan parquet")

    frame, gagal = load_parquet(tmp_path)

    assert len(frame) == 1
    assert gagal == 1


def test_to_bronze_menyimpan_de_lu_dan_nl() -> None:
    frame = pa.Table.from_pylist(
        [
            row(event_id="de", metadata=[("bidding_zone", "10Y1001A1001A82H")]),
            row(event_id="nl", country_code="NL"),
            row(event_id="gb", country_code="GB"),
        ],
        schema=SCHEMA,
    ).to_pandas()

    bronze = to_bronze_frame(frame)

    assert set(bronze["event_id"]) == {"de", "nl"}
    assert bronze.loc[bronze["event_id"] == "de", "series_id"].iloc[0] == "1"
    assert list(bronze.columns) == [field.name for field in BRONZE_SCHEMA]


def test_to_bronze_memilih_ingestion_terbaru() -> None:
    frame = pa.Table.from_pylist(
        [
            row(event_id="e1", value=100.0, ingestion_time=T0),
            row(
                event_id="e1",
                value=200.0,
                ingestion_time=T0 + timedelta(minutes=5),
            ),
        ],
        schema=SCHEMA,
    ).to_pandas()

    bronze = to_bronze_frame(frame)

    assert len(bronze) == 1
    assert bronze.loc[0, "value"] == 200.0


def test_to_silver_input_membawa_negara_dan_series() -> None:
    bronze = to_bronze_frame(
        pa.Table.from_pylist(
            [row(metadata=[("bidding_zone", "10Y1001A1001A82H")])],
            schema=SCHEMA,
        ).to_pandas()
    )

    silver = to_silver_input(bronze)

    assert silver.loc[0, "country"] == "de"
    assert silver.loc[0, "series_id"] == "1"
    assert silver.loc[0, "timestamp_utc"] == T0
