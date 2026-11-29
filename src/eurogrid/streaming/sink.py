"""Terbitkan event hasil consumer stream ke tabel Iceberg.

Consumer Redpanda menulis Parquet ke ``data/bronze/entsoe_actual_load``. Modul ini
membaca Parquet itu dan menerbitkan dua tabel Iceberg:

* ``bronze.entsoe_actual_load_stream`` -- event mentah yang sudah lolos validasi
  consumer (field wajib, negara, unit).
* ``silver.entsoe_actual_load_stream`` -- event yang lolos aturan kualitas
  ``entsoe_actual_load`` (rentang nilai, unit, duplikat).

Kedua tabel memakai kunci ``event_id`` sehingga terbit ulang bersifat idempoten.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds

from eurogrid.lineage import emit_job

BRONZE_TABLE = "bronze.entsoe_actual_load_stream"
SILVER_TABLE = "silver.entsoe_actual_load_stream"
DEFAULT_PATH = Path(
    os.getenv("ENTSOE_STREAM_PATH", "data/bronze/entsoe_actual_load")
)

BRONZE_SCHEMA = pa.schema(
    [
        pa.field("event_id", pa.string()),
        pa.field("source", pa.string()),
        pa.field("dataset", pa.string()),
        pa.field("country_code", pa.string()),
        pa.field("event_time", pa.timestamp("us", tz="UTC")),
        pa.field("ingestion_time", pa.timestamp("us", tz="UTC")),
        pa.field("value", pa.float64()),
        pa.field("unit", pa.string()),
        pa.field("series_id", pa.string()),
        pa.field("bidding_zone", pa.string()),
    ]
)


def _metadata_dict(value: Any) -> dict[str, str]:
    """Ubah kolom ``metadata`` (map PyArrow atau list pasangan) jadi dict."""
    if value is None:
        return {}
    if isinstance(value, dict):
        return {str(k): str(v) for k, v in value.items()}
    try:
        return {str(k): str(v) for k, v in list(value)}
    except (TypeError, ValueError):
        return {}


def load_parquet(path: Path | None = None) -> pd.DataFrame:
    """Baca semua Parquet hasil consumer; kosong bila belum ada berkas."""
    folder = Path(path or DEFAULT_PATH)
    berkas = list(folder.rglob("*.parquet")) if folder.exists() else []
    if not berkas:
        return pd.DataFrame()

    dataset = ds.dataset([str(item) for item in berkas], format="parquet")
    return dataset.to_table().to_pandas()


def to_bronze_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Rapikan event menjadi kolom tabel Bronze stream, tanpa duplikat."""
    if frame.empty:
        return pd.DataFrame(columns=[field.name for field in BRONZE_SCHEMA])

    work = frame.copy()
    metadata = work["metadata"].map(_metadata_dict)
    work["series_id"] = metadata.map(lambda item: item.get("series_id", ""))
    work["bidding_zone"] = metadata.map(
        lambda item: item.get("bidding_zone") or item.get("zone") or ""
    )
    work["bidding_zone"] = work["bidding_zone"].where(
        work["bidding_zone"] != "", work["country_code"]
    )
    work["event_time"] = pd.to_datetime(work["event_time"], utc=True)
    work["ingestion_time"] = pd.to_datetime(work["ingestion_time"], utc=True)
    work["value"] = work["value"].astype("float64")

    work = work.sort_values("ingestion_time").drop_duplicates(
        "event_id", keep="last"
    )
    return work[[field.name for field in BRONZE_SCHEMA]].reset_index(drop=True)


def to_silver_input(frame: pd.DataFrame) -> pd.DataFrame:
    """Petakan event stream ke kolom yang dipakai aturan Silver batch."""
    if frame.empty:
        return pd.DataFrame(
            columns=["timestamp_utc", "series_id", "value", "unit", "bidding_zone"]
        )

    return pd.DataFrame(
        {
            "timestamp_utc": pd.to_datetime(frame["event_time"], utc=True),
            "series_id": frame["series_id"],
            "value": frame["value"].astype("float64"),
            "unit": frame["unit"],
            "bidding_zone": frame["bidding_zone"],
        }
    )


def _append(catalog: Any, identifier: str, arrow_table: pa.Table) -> None:
    namespace = identifier.split(".")[0]
    catalog.create_namespace_if_not_exists(namespace)
    if catalog.table_exists(identifier):
        catalog.load_table(identifier).append(arrow_table)
    else:
        catalog.create_table(identifier, schema=arrow_table.schema).append(
            arrow_table
        )


def _existing_values(catalog: Any, identifier: str, column: str) -> set:
    if not catalog.table_exists(identifier):
        return set()
    frame = catalog.load_table(identifier).scan(
        selected_fields=(column,)
    ).to_pandas()
    return set(frame[column].tolist())


def publish_stream(
    path: str | Path | None = None, run_id: str | None = None
) -> dict[str, int]:
    """Terbitkan Bronze dan Silver stream; kembalikan jumlah baris baru."""
    from eurogrid.bronze.warehouse import build_catalog
    from eurogrid.silver.quality import validate_frame
    from eurogrid.silver.rules import RULES

    run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    catalog = build_catalog()

    raw = load_parquet(Path(path) if path else None)
    bronze = to_bronze_frame(raw)
    if not bronze.empty:
        sudah = _existing_values(catalog, BRONZE_TABLE, "event_id")
        bronze = bronze[~bronze["event_id"].isin(sudah)].reset_index(drop=True)
    if not bronze.empty:
        tabel_bronze = pa.Table.from_pandas(
            bronze, schema=BRONZE_SCHEMA, preserve_index=False
        )
        _append(catalog, BRONZE_TABLE, tabel_bronze)

    hasil = {"bronze": len(bronze), "silver": 0, "karantina": 0}
    if bronze.empty:
        return hasil

    outcome = validate_frame(
        to_silver_input(bronze),
        RULES["entsoe_actual_load"],
        run_id=run_id,
        dataset_label="entsoe_actual_load_stream",
    )
    silver = outcome.passed.copy()
    hasil["karantina"] = len(outcome.quarantine)

    if not silver.empty and catalog.table_exists(SILVER_TABLE):
        lama = catalog.load_table(SILVER_TABLE).scan().to_pandas()
        kunci_lama = set(
            zip(lama["series_id"], pd.to_datetime(lama["timestamp_utc"]))
        )
        penanda = [
            (series, waktu) not in kunci_lama
            for series, waktu in zip(
                silver["series_id"], pd.to_datetime(silver["timestamp_utc"])
            )
        ]
        silver = silver[penanda].reset_index(drop=True)

    if not silver.empty:
        _append(
            catalog,
            SILVER_TABLE,
            pa.Table.from_pandas(silver, preserve_index=False),
        )
        hasil["silver"] = len(silver)

    emit_job(
        job_name="stream.publish",
        run_id=run_id,
        inputs=["source.entsoe-api.actual_load"],
        outputs=[BRONZE_TABLE, SILVER_TABLE],
    )
    return hasil


def main() -> int:
    hasil = publish_stream()
    print(
        f"Bronze stream: {hasil['bronze']} baris | "
        f"Silver stream: {hasil['silver']} baris | "
        f"karantina: {hasil['karantina']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
