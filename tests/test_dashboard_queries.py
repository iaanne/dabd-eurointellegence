from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from eurogrid.dashboard.queries import (
    CARDS,
    TIMEZONES,
    average_price,
    average_renewable_share,
    build_queries,
    country_label,
    default_filters,
    forecast_plot_data,
    latest_event_date_query,
    mean_forecast_error,
    mean_reconciliation_diff_mw,
    mean_reconciliation_diff_pct,
    normalize_filters,
    peak_load,
    reconciliation_overlap_hours,
    timezone_label,
    timezone_short,
    zone_label,
)


def test_default_filters_tujuh_hari_berakhir_kemarin() -> None:
    filters = default_filters(date(2026, 11, 29))

    assert filters.start == date(2026, 11, 22)
    assert filters.end == date(2026, 11, 28)
    assert filters.country == "de"
    assert filters.bzn == "DE-LU"


def test_label_negara_dan_zona_mudah_dibaca() -> None:
    assert country_label("de") == "Jerman (DE)"
    assert country_label("nl") == "Belanda (NL)"
    assert country_label("gb") == "Britania Raya (GB)"
    assert zone_label("DE-LU") == "Jerman-Luksemburg (DE-LU)"
    assert zone_label("NL") == "Belanda (NL)"
    assert zone_label("GB") == "Britania Raya (GB)"


def test_label_zona_waktu() -> None:
    assert TIMEZONES == ("UTC", "Europe/Berlin", "Asia/Jakarta")
    assert timezone_label("Asia/Jakarta") == "WIB (UTC+7)"
    assert timezone_short("Asia/Jakarta") == "WIB"
    assert timezone_short("Europe/Berlin") == "CET/CEST"


def test_default_filters_memakai_tanggal_data_terakhir() -> None:
    filters = default_filters(today=date(2026, 11, 29), latest=date(2026, 11, 22))

    assert filters.end == date(2026, 11, 22)
    assert filters.start == date(2026, 11, 16)


def test_latest_event_date_query_menunjuk_tabel_gold() -> None:
    assert "iceberg.gold.mart_hourly_mix" in latest_event_date_query()


def test_normalize_filters_menormalkan_negara() -> None:
    filters = normalize_filters(
        "2026-11-01",
        "2026-11-07",
        country="DE",
        bzn="DE-LU",
    )

    assert filters.start == date(2026, 11, 1)
    assert filters.end == date(2026, 11, 7)
    assert filters.country == "de"


def test_normalize_filters_menolak_tanggal_terbalik() -> None:
    with pytest.raises(ValueError, match="lebih besar"):
        normalize_filters("2026-11-10", "2026-11-01")


def test_normalize_filters_menolak_identifier_berbahaya() -> None:
    with pytest.raises(ValueError, match="tidak valid"):
        normalize_filters(
            "2026-11-01",
            "2026-11-07",
            country="de'; DROP TABLE x; --",
        )


def test_build_queries_mencakup_semua_kartu() -> None:
    filters = normalize_filters("2026-11-01", "2026-11-07", bzn="DE-LU")
    queries = build_queries(filters)

    assert set(queries) == set(CARDS)
    assert "DATE '2026-11-01'" in queries["price"]
    assert "bzn = 'DE-LU'" in queries["price"]
    assert "country = 'de'" in queries["renewable_share"]
    assert "mart_forecast_features" in queries["reconciliation"]
    assert "bzn = 'DE-LU'" in queries["reconciliation"]
    assert "DATE '2026-11-01'" not in queries["freshness"]


def test_kpi_dihitung_dari_kolom_yang_benar() -> None:
    price = pd.DataFrame({"avg_price_eur_mwh": [80.0, 100.0, None]})
    load = pd.DataFrame({"peak_load_mw": [50000.0, 62000.0]})
    share = pd.DataFrame({"renewable_share_of_load_pct": [40.0, 60.0, 50.0]})
    forecast = pd.DataFrame({"abs_error_mw": [100.0, 300.0]})

    assert average_price(price) == pytest.approx(90.0)
    assert peak_load(load) == pytest.approx(62000.0)
    assert average_renewable_share(share) == pytest.approx(50.0)
    assert mean_forecast_error(forecast) == pytest.approx(200.0)


def test_kpi_kembali_none_saat_data_kosong() -> None:
    kosong = pd.DataFrame(columns=["avg_price_eur_mwh"])

    assert average_price(kosong) is None
    assert peak_load(None) is None
    assert average_renewable_share(None) is None
    assert mean_forecast_error(None) is None
    assert mean_reconciliation_diff_mw(None) is None
    assert mean_reconciliation_diff_pct(kosong) is None
    assert reconciliation_overlap_hours(kosong) == 0


def test_kpi_rekonsiliasi_dihitung_dari_kolom_yang_benar() -> None:
    frame = pd.DataFrame(
        {
            "diff_mw": [100.0, -300.0, None],
            "abs_diff_pct": [2.0, 4.0, None],
        }
    )

    assert mean_reconciliation_diff_mw(frame) == pytest.approx(200.0)
    assert mean_reconciliation_diff_pct(frame) == pytest.approx(3.0)
    assert reconciliation_overlap_hours(frame) == 2


def test_grafik_forecast_menampilkan_prediksi_belum_ada_aktual() -> None:
    frame = pd.DataFrame(
        {
            "timestamp_utc": pd.to_datetime(
                ["2026-12-20T23:00:00Z", "2026-12-21T00:00:00Z"],
                utc=True,
            ),
            "predicted_load_mw": [52000.0, 53000.0],
            "actual_load_mw": [51500.0, None],
        }
    )

    plot_data = forecast_plot_data(frame)

    assert len(plot_data) == 3
    assert (
        plot_data.loc[
            (plot_data["timestamp_utc"] == pd.Timestamp("2026-12-21T00:00:00Z"))
            & (plot_data["seri"] == "prediksi"),
            "beban_mw",
        ].iloc[0]
        == 53000.0
    )
