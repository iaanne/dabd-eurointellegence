"""Terbitkan event hasil consumer stream ke tabel Iceberg.

Consumer Redpanda menulis Parquet ke ``data/bronze/entsoe_actual_load``. Modul ini
membaca Parquet itu dan menerbitkan dua tabel Iceberg:

* ``bronze.entsoe_actual_load_stream`` -- event mentah dengan grain per event.
* ``silver.entsoe_actual_load_stream`` -- event yang lolos aturan kualitas
  ``entsoe_actual_load`` dan sudah dinormalkan ke kolom batch.

Hanya ``DE_LU`` dan ``NL`` yang diterbitkan. Berkas parquet kosong atau rusak
dilewati agar satu berkas gagal tidak menghentikan seluruh run.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from eurogrid.config import load_settings
from eurogrid.lineage import emit_job

BRONZE_TABLE = "bronze.entsoe_actual_load_stream"
SILVER_TABLE = "silver.entsoe_actual_load_stream"
DEFAULT_COUNTRY = "DE_LU"
PUBLISHED_COUNTRIES = frozenset({"DE_LU", "NL"})
COUNTRY_NAMES = {"DE_LU": "de", "NL": "nl", "GB": "gb"}
SERIES_ID = "1"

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


def default_path() -> Path:
    """Folder parquet stream, mengikuti ``EUROGRID_DATA_DIR`` bila diisi."""
    configured = os.getenv("ENTSOE_STREAM_PATH")
    if configured:
        return Path(configured)
    return load_settings().data_dir / "bronze" / "entsoe_actual_load"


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


def load_parquet(path: Path | None = None) -> tuple[pd.DataFrame, int]:
    """Baca Parquet yang tidak kosong; kembalikan frame dan jumlah berkas gagal."""
    folder = Path(path or default_path())
    if not folder.exists():
        return pd.DataFrame(), 0

    files = [item for item in folder.rglob("*.parquet") if item.stat().st_size > 0]
    if not files:
        return pd.DataFrame(), 0

    try:
        dataset = ds.dataset([str(item) for item in files], format="parquet")
        return dataset.to_table().to_pandas(), 0
    except Exception:
        frames: list[pd.DataFrame] = []
        gagal = 0
        for item in files:
            try:
                frames.append(pq.read_table(item).to_pandas())
            except Exception:
                gagal += 1
        if not frames:
            return pd.DataFrame(), gagal
        return pd.concat(frames, ignore_index=True), gagal


def to_bronze_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Rapikan event menjadi kolom tabel Bronze stream, tanpa duplikat."""
    if frame.empty:
        return pd.DataFrame(columns=[field.name for field in BRONZE_SCHEMA])

    work = frame.copy()
    if "country_code" in work.columns:
        work = work[work["country_code"].isin(PUBLISHED_COUNTRIES)]
    if work.empty:
        return pd.DataFrame(columns=[field.name for field in BRONZE_SCHEMA])

    metadata = work["metadata"].map(_metadata_dict)
    work["series_id"] = metadata.map(
        lambda item: item.get("series_id") or SERIES_ID
    )
    work["bidding_zone"] = metadata.map(
        lambda item: item.get("bidding_zone") or item.get("zone") or ""
    )
    work["bidding_zone"] = work["bidding_zone"].where(
        work["bidding_zone"] != "", work["country_code"]
    )
    work["event_time"] = pd.to_datetime(work["event_time"], utc=True)
    work["ingestion_time"] = pd.to_datetime(work["ingestion_time"], utc=True)
    work["value"] = pd.to_numeric(work["value"], errors="coerce")
    work = work.dropna(subset=["event_id", "event_time", "value"])

    work = work.sort_values("ingestion_time").drop_duplicates(
        "event_id", keep="last"
    )
    return work[[field.name for field in BRONZE_SCHEMA]].reset_index(drop=True)


def to_silver_input(frame: pd.DataFrame) -> pd.DataFrame:
    """Petakan event Bronze ke kolom yang dipakai aturan Silver batch."""
    if frame.empty:
        return pd.DataFrame(
            columns=[
                "timestamp_utc",
                "series_id",
                "value",
                "unit",
                "bidding_zone",
                "country",
            ]
        )

    country_code = frame["country_code"].astype("string")
    country = country_code.map(COUNTRY_NAMES).fillna(country_code.str.lower())
    return pd.DataFrame(
        {
            "timestamp_utc": pd.to_datetime(frame["event_time"], utc=True),
            "series_id": frame["series_id"].fillna(SERIES_ID).replace("", SERIES_ID),
            "value": pd.to_numeric(frame["value"], errors="coerce"),
            "unit": frame["unit"],
            "bidding_zone": frame["bidding_zone"],
            "country": country,
        }
    )


def _append(catalog: Any, identifier: str, arrow_table: pa.Table) -> None:
    namespace = identifier.split(".")[0]
    catalog.create_namespace_if_not_exists(namespace)
    if catalog.table_exists(identifier):
        table = catalog.load_table(identifier)
        existing = [field.name for field in table.schema().fields]
        arrow_table = arrow_table.select(existing)
        table.append(arrow_table)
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


def _silver_keys(catalog: Any) -> set[tuple]:
    if not catalog.table_exists(SILVER_TABLE):
        return set()
    frame = catalog.load_table(SILVER_TABLE).scan(
        selected_fields=("series_id", "timestamp_utc", "bidding_zone")
    ).to_pandas()
    timestamps = pd.to_datetime(frame["timestamp_utc"], utc=True)
    return set(
        zip(
            frame["series_id"].astype(str),
            timestamps,
            frame["bidding_zone"].astype(str),
        )
    )


def publish_stream(
    path: str | Path | None = None, run_id: str | None = None
) -> dict[str, int]:
    """Terbitkan Bronze dan Silver stream; kembalikan jumlah baris baru."""
    from eurogrid.bronze.warehouse import build_catalog
    from eurogrid.silver.quality import validate_frame
    from eurogrid.silver.rules import RULES

    run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    catalog = build_catalog()

    raw, bad_files = load_parquet(Path(path) if path else None)
    bronze = to_bronze_frame(raw)
    baru = pd.DataFrame(columns=[field.name for field in BRONZE_SCHEMA])
    if not bronze.empty:
        sudah = _existing_values(catalog, BRONZE_TABLE, "event_id")
        baru = bronze[~bronze["event_id"].isin(sudah)].reset_index(drop=True)
    if not baru.empty:
        _append(
            catalog,
            BRONZE_TABLE,
            pa.Table.from_pandas(baru, schema=BRONZE_SCHEMA, preserve_index=False),
        )

    hasil = {
        "bronze": len(baru),
        "silver": 0,
        "karantina": 0,
        "berkas_gagal": bad_files,
    }

    # Silver dibangun dari seluruh isi Bronze, bukan hanya baris baru, supaya
    # kegagalan penulisan Silver pada run sebelumnya bisa dipulihkan.
    if catalog.table_exists(BRONZE_TABLE):
        bronze_all = catalog.load_table(BRONZE_TABLE).scan().to_pandas()
    else:
        bronze_all = bronze
    silver_input = to_silver_input(bronze_all)
    if silver_input.empty:
        return hasil

    sudah_silver = _silver_keys(catalog)
    penanda = [
        (str(series), waktu, str(zone)) not in sudah_silver
        for series, waktu, zone in zip(
            silver_input["series_id"].astype(str),
            pd.to_datetime(silver_input["timestamp_utc"], utc=True),
            silver_input["bidding_zone"].astype(str),
        )
    ]
    pending = silver_input[penanda].reset_index(drop=True)
    if pending.empty:
        return hasil

    outcome = validate_frame(
        pending,
        RULES["entsoe_actual_load"],
        run_id=run_id,
        dataset_label="entsoe_actual_load_stream",
    )
    hasil["karantina"] = len(outcome.quarantine)
    silver = outcome.passed
    if not silver.empty:
        table = pa.Table.from_pandas(silver, preserve_index=False)
        _append(catalog, SILVER_TABLE, table)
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
        f"karantina: {hasil['karantina']} | "
        f"berkas gagal: {hasil['berkas_gagal']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
