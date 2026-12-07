from __future__ import annotations

import pandas as pd

from eurogrid.gold.warehouse import merge_actual_load


def frame(
    value: float,
    timestamp: str,
    *,
    country: str = "de",
    series_id: str = "1",
) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "bidding_zone": "10Y1001A1001A82H",
                "series_id": series_id,
                "country": country,
                "timestamp_utc": pd.Timestamp(timestamp, tz="UTC"),
                "value": value,
                "unit": "MW",
            }
        ]
    )


def test_stream_menang_pada_kunci_yang_sama() -> None:
    batch = frame(100.0, "2026-11-16T10:00:00Z")
    stream = frame(200.0, "2026-11-16T10:00:00Z")

    merged = merge_actual_load(batch, stream)

    assert len(merged) == 1
    assert merged.loc[0, "value"] == 200.0


def test_baris_unik_dari_kedua_sumber_dipertahankan() -> None:
    batch = frame(100.0, "2026-11-16T10:00:00Z")
    stream = frame(200.0, "2026-11-16T10:15:00Z")

    merged = merge_actual_load(batch, stream)

    assert len(merged) == 2
    assert list(merged["value"]) == [100.0, 200.0]


def test_negara_lain_dari_stream_dipertahankan() -> None:
    batch = frame(100.0, "2026-11-16T10:00:00Z")
    stream = frame(200.0, "2026-11-16T10:15:00Z", country="NL")

    merged = merge_actual_load(batch, stream)

    assert len(merged) == 2
    assert set(merged["country"]) == {"de", "nl"}
    assert merged.loc[merged["country"] == "nl", "value"].iloc[0] == 200.0


def test_series_kosong_disamakan_menjadi_satu() -> None:
    batch = frame(100.0, "2026-11-16T10:00:00Z")
    stream = frame(200.0, "2026-11-16T10:00:00Z", series_id="")

    merged = merge_actual_load(batch, stream)

    assert len(merged) == 1
    assert merged.loc[0, "series_id"] == "1"
    assert merged.loc[0, "value"] == 200.0


def test_kosong_ditangani() -> None:
    assert merge_actual_load(pd.DataFrame(), pd.DataFrame()).empty
    batch = frame(100.0, "2026-11-16T10:00:00Z")
    assert len(merge_actual_load(batch, pd.DataFrame())) == 1
