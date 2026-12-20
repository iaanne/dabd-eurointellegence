"""Filter dan query untuk dashboard Streamlit Gold (F-13).

Modul ini tidak mengimpor Streamlit, sehingga logika filter dan SQL dapat diuji
tanpa menjalankan antarmuka.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

from ..gold.queries import GOLD_QUERIES, render_query, validate_date_range

COUNTRIES = ("de", "nl")
BIDDING_ZONES = ("DE-LU", "NL")
ZONES_BY_COUNTRY = {"de": ("DE-LU",), "nl": ("NL",)}
TIMEZONES = ("UTC", "Europe/Berlin", "Asia/Jakarta")

TIMEZONE_LABELS = {
    "UTC": "UTC",
    "Europe/Berlin": "Europe/Berlin (CET/CEST)",
    "Asia/Jakarta": "WIB (UTC+7)",
}

TIMEZONE_SHORT = {
    "UTC": "UTC",
    "Europe/Berlin": "CET/CEST",
    "Asia/Jakarta": "WIB",
}

COUNTRY_LABELS = {
    "de": "Jerman (DE)",
    "nl": "Belanda (NL)",
    "gb": "Britania Raya (GB)",
}

ZONE_LABELS = {
    "DE-LU": "Jerman-Luksemburg (DE-LU)",
    "NL": "Belanda (NL)",
    "GB": "Britania Raya (GB)",
}


def country_label(code: str) -> str:
    """Label negara yang mudah dibaca, tetap menyertakan kode sumber."""
    return COUNTRY_LABELS.get(str(code).strip().lower(), str(code).upper())


def zone_label(code: str) -> str:
    """Label zona harga yang mudah dibaca."""
    return ZONE_LABELS.get(str(code).strip(), str(code))


def timezone_label(code: str) -> str:
    """Label zona waktu untuk pemilih di sidebar."""
    return TIMEZONE_LABELS.get(str(code).strip(), str(code))


def timezone_short(code: str) -> str:
    """Label pendek zona waktu untuk sumbu grafik."""
    return TIMEZONE_SHORT.get(str(code).strip(), str(code))
DEFAULT_LOOKBACK_DAYS = 7

# Nama kartu dashboard -> nama query di registri Gold.
CARDS: dict[str, str] = {
    "generation_mix": "hourly_generation_mix",
    "renewable_share": "hourly_renewable_share",
    "peak_load": "daily_peak_load_hours",
    "price": "daily_price_summary",
    "forecast": "load_forecast_vs_actual",
    "forecast_day_ahead": "load_forecast_day_ahead_vs_actual",
    "reconciliation": "load_source_reconciliation",
    "freshness": "gold_mart_freshness",
}


@dataclass(frozen=True)
class DashboardFilters:
    """Rentang tanggal dan dimensi yang dipilih pengguna."""

    start: date
    end: date
    country: str = "de"
    bzn: str = "DE-LU"


def default_filters(
    today: date | None = None, latest: date | None = None
) -> DashboardFilters:
    """Rentang bawaan tujuh hari yang berakhir kemarin atau di tanggal data terakhir."""
    end = latest or (today or date.today()) - timedelta(days=1)
    start = end - timedelta(days=DEFAULT_LOOKBACK_DAYS - 1)
    return DashboardFilters(start=start, end=end)


def latest_event_date_query() -> str:
    """SQL untuk mengetahui tanggal terakhir yang tersedia di Gold."""
    return "SELECT MAX(event_date) AS latest_event_date FROM iceberg.gold.mart_hourly_mix"


def normalize_filters(
    start_date: str,
    end_date: str,
    *,
    country: str = "de",
    bzn: str = "DE-LU",
) -> DashboardFilters:
    """Validasi input pengguna dengan aturan yang sama seperti query Gold."""
    safe_start, safe_end = validate_date_range(start_date, end_date)
    safe_country = str(country).strip().lower()
    safe_bzn = str(bzn).strip()

    # render_query menolak identifier berbahaya dan tanggal di luar format.
    render_query(
        "hourly_generation_mix",
        start_date=safe_start,
        end_date=safe_end,
        country=safe_country,
        bzn=safe_bzn,
    )
    return DashboardFilters(
        start=date.fromisoformat(safe_start),
        end=date.fromisoformat(safe_end),
        country=safe_country,
        bzn=safe_bzn,
    )


def build_queries(filters: DashboardFilters) -> dict[str, str]:
    """Bangun SQL untuk semua kartu dari satu set filter."""
    queries: dict[str, str] = {}
    for card, name in CARDS.items():
        query = GOLD_QUERIES[name]
        if query.uses_date_range:
            queries[card] = render_query(
                name,
                start_date=filters.start.isoformat(),
                end_date=filters.end.isoformat(),
                country=filters.country,
                bzn=filters.bzn,
            )
        else:
            queries[card] = render_query(name)
    return queries


def _numeric(frame: pd.DataFrame | None, column: str) -> pd.Series:
    if frame is None or frame.empty or column not in frame:
        return pd.Series(dtype="float64")
    return pd.to_numeric(frame[column], errors="coerce").dropna()


def average_price(frame: pd.DataFrame | None) -> float | None:
    """Rata-rata harga harian pada rentang yang dipilih."""
    values = _numeric(frame, "avg_price_eur_mwh")
    return float(values.mean()) if not values.empty else None


def peak_load(frame: pd.DataFrame | None) -> float | None:
    """Beban puncak tertinggi pada rentang yang dipilih."""
    values = _numeric(frame, "peak_load_mw")
    return float(values.max()) if not values.empty else None


def average_renewable_share(frame: pd.DataFrame | None) -> float | None:
    """Rata-rata porsi energi terbarukan terhadap beban."""
    values = _numeric(frame, "renewable_share_of_load_pct")
    return float(values.mean()) if not values.empty else None


def mean_forecast_error(frame: pd.DataFrame | None) -> float | None:
    """Rata-rata galat absolut prediksi beban dalam MW."""
    values = _numeric(frame, "abs_error_mw")
    return float(values.mean()) if not values.empty else None


def forecast_plot_data(frame: pd.DataFrame | None) -> pd.DataFrame:
    """Siapkan prediksi aktual maupun future untuk grafik."""
    columns = ["timestamp_utc", "seri", "beban_mw"]
    required = {"timestamp_utc", "predicted_load_mw", "actual_load_mw"}
    if frame is None or frame.empty or not required.issubset(frame.columns):
        return pd.DataFrame(columns=columns)

    data = frame.dropna(subset=["timestamp_utc", "predicted_load_mw"])
    if data.empty:
        return pd.DataFrame(columns=columns)
    tidy = data.melt(
        id_vars="timestamp_utc",
        value_vars=["predicted_load_mw", "actual_load_mw"],
        var_name="seri",
        value_name="beban_mw",
    ).dropna(subset=["beban_mw"])
    tidy["seri"] = tidy["seri"].map(
        {"predicted_load_mw": "prediksi", "actual_load_mw": "aktual"}
    )
    return tidy


def mean_reconciliation_diff_mw(frame: pd.DataFrame | None) -> float | None:
    """Rata-rata selisih absolut beban Energy-Charts terhadap ENTSO-E dalam MW."""
    values = _numeric(frame, "diff_mw").abs()
    return float(values.mean()) if not values.empty else None


def mean_reconciliation_diff_pct(frame: pd.DataFrame | None) -> float | None:
    """Rata-rata selisih persen beban Energy-Charts terhadap ENTSO-E."""
    values = _numeric(frame, "abs_diff_pct")
    return float(values.mean()) if not values.empty else None


def reconciliation_overlap_hours(frame: pd.DataFrame | None) -> int:
    """Jumlah jam irisan yang dipakai untuk rekonsiliasi."""
    return int(_numeric(frame, "abs_diff_pct").count())
