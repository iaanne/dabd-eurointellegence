from __future__ import annotations

import pandas as pd

from eurogrid.streaming.sink import BRONZE_SCHEMA, to_bronze_frame, to_silver_input


def _frame(metadata, event_id="e1", nilai=50000.0) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "event_id": event_id,
                "source": "entsoe-api",
                "dataset": "actual_load",
                "country_code": "DE_LU",
                "event_time": pd.Timestamp("2026-11-29T00:00:00Z"),
                "ingestion_time": pd.Timestamp("2026-11-29T00:01:00Z"),
                "value": nilai,
                "unit": "MW",
                "metadata": metadata,
            }
        ]
    )


def test_metadata_dipetakan_ke_kolom_tabel() -> None:
    bronze = to_bronze_frame(
        _frame([("series_id", "actual_load"), ("bidding_zone", "DE-LU")])
    )

    assert list(bronze.columns) == [field.name for field in BRONZE_SCHEMA]
    assert bronze.loc[0, "series_id"] == "actual_load"
    assert bronze.loc[0, "bidding_zone"] == "DE-LU"


def test_bidding_zone_jatuh_ke_kode_negara() -> None:
    bronze = to_bronze_frame(_frame([("series_id", "actual_load")]))

    assert bronze.loc[0, "bidding_zone"] == "DE_LU"


def test_event_id_ganda_disimpan_yang_terakhir() -> None:
    frame = pd.concat(
        [
            _frame([("series_id", "actual_load")], nilai=10.0),
            _frame([("series_id", "actual_load")], nilai=20.0),
        ],
        ignore_index=True,
    )
    frame.loc[1, "ingestion_time"] = pd.Timestamp("2026-11-29T00:05:00Z")

    bronze = to_bronze_frame(frame)

    assert len(bronze) == 1
    assert bronze.loc[0, "value"] == 20.0


def test_pemetaan_kolom_untuk_aturan_silver() -> None:
    bronze = to_bronze_frame(
        _frame([("series_id", "actual_load"), ("bidding_zone", "DE-LU")])
    )

    silver = to_silver_input(bronze)

    assert list(silver.columns) == [
        "timestamp_utc",
        "series_id",
        "value",
        "unit",
        "bidding_zone",
    ]
    assert silver.loc[0, "timestamp_utc"] == pd.Timestamp("2026-11-29T00:00:00Z")


def test_frame_kosong_tidak_melempar() -> None:
    kosong = pd.DataFrame()

    assert to_bronze_frame(kosong).empty
    assert to_silver_input(kosong).empty
