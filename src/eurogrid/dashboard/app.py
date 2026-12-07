"""Dashboard analitik Gold dengan Streamlit (F-13).

Menampilkan empat metrik bisnis, empat grafik, dan indikator freshness dari tabel
``gold.*`` lewat Trino. Dashboard menyegarkan diri setiap 60 detik tanpa memuat
ulang halaman.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timezone

import pandas as pd
import plotly.express as px
import streamlit as st
import trino
from dotenv import load_dotenv

from eurogrid.dashboard.queries import (
    BIDDING_ZONES,
    COUNTRIES,
    TIMEZONES,
    ZONES_BY_COUNTRY,
    DashboardFilters,
    average_price,
    average_renewable_share,
    build_queries,
    country_label,
    default_filters,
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

load_dotenv()

TRINO_HOST = os.getenv("TRINO_HOST", "localhost")
TRINO_PORT = int(os.getenv("TRINO_PORT", "8081"))
TRINO_USER = os.getenv("TRINO_USER", "eurogrid")
TRINO_CATALOG = os.getenv("TRINO_CATALOG", "iceberg")
TRINO_SCHEMA = os.getenv("TRINO_SCHEMA", "gold")
REFRESH_SECONDS = int(os.getenv("DASHBOARD_REFRESH_SECONDS", "60"))

BUSINESS_CARDS = (
    "generation_mix",
    "renewable_share",
    "peak_load",
    "price",
    "forecast",
    "forecast_day_ahead",
    "reconciliation",
)


st.set_page_config(page_title="EuroGrid Intelligence", layout="wide")


def run_query(sql: str) -> pd.DataFrame:
    """Jalankan satu query ke Trino dan kembalikan hasil sebagai DataFrame."""
    connection = trino.dbapi.connect(
        host=TRINO_HOST,
        port=TRINO_PORT,
        user=TRINO_USER,
        catalog=TRINO_CATALOG,
        schema=TRINO_SCHEMA,
    )
    try:
        cursor = connection.cursor()
        cursor.execute(sql)
        rows = cursor.fetchall()
        columns = [column[0] for column in cursor.description or []]
    finally:
        connection.close()
    return pd.DataFrame(rows, columns=columns)


def latest_gold_date() -> date | None:
    """Tanggal data terakhir di Gold, atau None bila Trino tidak dapat dibaca."""
    try:
        frame = run_query(latest_event_date_query())
    except Exception:  # noqa: BLE001 - dashboard tetap harus tampil
        return None
    if frame.empty:
        return None
    value = pd.to_datetime(frame.iloc[0, 0], errors="coerce")
    return None if pd.isna(value) else value.date()


def load_frames(queries: dict[str, str]) -> tuple[dict[str, pd.DataFrame], dict[str, str]]:
    """Ambil semua kartu; kegagalan satu tabel tidak menjatuhkan dashboard."""
    frames: dict[str, pd.DataFrame] = {}
    errors: dict[str, str] = {}
    for card, sql in queries.items():
        try:
            frames[card] = run_query(sql)
        except Exception as exc:  # noqa: BLE001 - pesan ditampilkan ke pengguna
            errors[card] = str(exc)
    return frames, errors


def _has(frame: pd.DataFrame | None, *columns: str) -> bool:
    """True bila frame tidak kosong dan memuat semua kolom yang diminta."""
    return (
        frame is not None
        and not frame.empty
        and all(column in frame.columns for column in columns)
    )


def _display_frame(frame: pd.DataFrame, timezone_name: str, columns: tuple[str, ...]) -> pd.DataFrame:
    """Ubah kolom waktu dari UTC ke zona tampilan tanpa offset di label."""
    data = frame.copy()
    for column in columns:
        if column in data.columns:
            data[column] = (
                pd.to_datetime(data[column], utc=True)
                .dt.tz_convert(timezone_name)
                .dt.tz_localize(None)
            )
    return data


def _time_axis(fig, timezone_name: str, *, hourly: bool) -> None:
    if hourly:
        fig.update_xaxes(
            tickformat="%d %b %H:%M",
            nticks=12,
            tickangle=-35,
            title_text=f"Waktu ({timezone_short(timezone_name)})",
        )
    else:
        fig.update_xaxes(tickformat="%d %b", title_text="Tanggal")


def mix_figure(frame: pd.DataFrame, timezone_name: str):
    if not _has(frame, "hour_utc", "avg_mw", "energy_group"):
        return None
    data = _display_frame(
        frame[frame["energy_group"] != "load"].dropna(subset=["hour_utc", "avg_mw"]),
        timezone_name,
        ("hour_utc",),
    )
    if data.empty:
        return None
    data = (
        data.groupby(["hour_utc", "energy_group"], as_index=False)["avg_mw"]
        .sum()
        .sort_values("hour_utc")
    )
    fig = px.bar(
        data,
        x="hour_utc",
        y="avg_mw",
        color="energy_group",
        barmode="stack",
        labels={
            "hour_utc": f"Jam ({timezone_short(timezone_name)})",
            "avg_mw": "Daya (MW)",
            "energy_group": "Kelompok",
        },
        title="Bauran pembangkitan per jam",
    )
    _time_axis(fig, timezone_name, hourly=True)
    return fig


def renewable_figure(frame: pd.DataFrame, timezone_name: str):
    if not _has(frame, "hour_utc", "renewable_share_of_load_pct"):
        return None
    data = _display_frame(
        frame.dropna(subset=["hour_utc", "renewable_share_of_load_pct"]),
        timezone_name,
        ("hour_utc",),
    )
    if data.empty:
        return None
    fig = px.line(
        data.sort_values("hour_utc"),
        x="hour_utc",
        y="renewable_share_of_load_pct",
        markers=True,
        labels={
            "hour_utc": f"Jam ({timezone_short(timezone_name)})",
            "renewable_share_of_load_pct": "Porsi terhadap beban (%)",
        },
        title="Porsi energi terbarukan",
    )
    _time_axis(fig, timezone_name, hourly=True)
    return fig


def price_figure(frame: pd.DataFrame, timezone_name: str):
    if not _has(frame, "event_date", "avg_price_eur_mwh"):
        return None
    data = frame.dropna(subset=["event_date", "avg_price_eur_mwh"])
    if data.empty:
        return None
    fig = px.line(
        data.sort_values("event_date"),
        x="event_date",
        y="avg_price_eur_mwh",
        markers=True,
        labels={
            "event_date": "Tanggal",
            "avg_price_eur_mwh": "Harga (EUR/MWh)",
        },
        title="Harga day-ahead harian",
    )
    _time_axis(fig, timezone_name, hourly=False)
    return fig


def reconciliation_figure(frame: pd.DataFrame, timezone_name: str):
    if not _has(
        frame, "timestamp_utc", "energy_charts_load_mw", "entsoe_load_mw"
    ):
        return None
    data = _display_frame(
        frame.dropna(subset=["timestamp_utc"]),
        timezone_name,
        ("timestamp_utc",),
    )
    if data.empty:
        return None
    tidy = data.melt(
        id_vars="timestamp_utc",
        value_vars=["energy_charts_load_mw", "entsoe_load_mw"],
        var_name="seri",
        value_name="beban_mw",
    ).dropna(subset=["beban_mw"])
    if tidy.empty:
        return None
    tidy["seri"] = tidy["seri"].map(
        {"energy_charts_load_mw": "Energy-Charts", "entsoe_load_mw": "ENTSO-E"}
    )
    fig = px.line(
        tidy.sort_values("timestamp_utc"),
        x="timestamp_utc",
        y="beban_mw",
        color="seri",
        labels={
            "timestamp_utc": f"Waktu ({timezone_short(timezone_name)})",
            "beban_mw": "Beban (MW)",
            "seri": "Sumber",
        },
        title="Rekonsiliasi beban",
    )
    _time_axis(fig, timezone_name, hourly=True)
    return fig


def forecast_figure(frame: pd.DataFrame, timezone_name: str, *, title: str = "Prediksi versus beban aktual"):
    if not _has(
        frame, "timestamp_utc", "predicted_load_mw", "actual_load_mw"
    ):
        return None
    data = _display_frame(
        frame.dropna(subset=["timestamp_utc", "predicted_load_mw", "actual_load_mw"]),
        timezone_name,
        ("timestamp_utc",),
    )
    if data.empty:
        return None
    tidy = data.melt(
        id_vars="timestamp_utc",
        value_vars=["predicted_load_mw", "actual_load_mw"],
        var_name="seri",
        value_name="beban_mw",
    )
    tidy["seri"] = tidy["seri"].map(
        {"predicted_load_mw": "prediksi", "actual_load_mw": "aktual"}
    )
    fig = px.line(
        tidy.sort_values("timestamp_utc"),
        x="timestamp_utc",
        y="beban_mw",
        color="seri",
        labels={"timestamp_utc": f"Waktu ({timezone_short(timezone_name)})", "beban_mw": "Beban (MW)", "seri": "Seri"},
        title=title,
    )
    _time_axis(fig, timezone_name, hourly=True)
    return fig


def _metric(value: float | None, unit: str) -> str:
    if value is None:
        return "tidak ada data"
    return f"{value:,.1f} {unit}"


@st.fragment(run_every=REFRESH_SECONDS)
def render_dashboard(filters: DashboardFilters, display_timezone: str) -> None:
    frames, errors = load_frames(build_queries(filters))

    st.caption(
        "Rentang {} sampai {} · negara {} · zona {} · waktu grafik {} · data ditarik {} UTC".format(
            filters.start.isoformat(),
            filters.end.isoformat(),
            country_label(filters.country),
            zone_label(filters.bzn),
            timezone_label(display_timezone),
            datetime.now(timezone.utc).strftime("%H:%M:%S"),
        )
    )

    columns = st.columns(4)
    columns[0].metric(
        "Harga rata-rata", _metric(average_price(frames.get("price")), "EUR/MWh")
    )
    columns[1].metric(
        "Beban puncak", _metric(peak_load(frames.get("peak_load")), "MW")
    )
    columns[2].metric(
        "Porsi terbarukan",
        _metric(average_renewable_share(frames.get("renewable_share")), "%"),
    )
    columns[3].metric(
        "Galat prediksi", _metric(mean_forecast_error(frames.get("forecast")), "MW")
    )

    left, right = st.columns(2)
    with left:
        figure = mix_figure(frames.get("generation_mix", pd.DataFrame()), display_timezone)
        if figure is None:
            st.info("Belum ada data bauran pembangkitan pada rentang ini.")
        else:
            st.plotly_chart(figure)
        figure = price_figure(frames.get("price", pd.DataFrame()), display_timezone)
        if figure is None:
            st.info("Belum ada data harga pada rentang ini.")
        else:
            st.plotly_chart(figure)
    with right:
        figure = renewable_figure(frames.get("renewable_share", pd.DataFrame()), display_timezone)
        if figure is None:
            st.info("Belum ada data porsi terbarukan pada rentang ini.")
        else:
            st.plotly_chart(figure)
        figure = forecast_figure(frames.get("forecast", pd.DataFrame()), display_timezone)
        if figure is None:
            st.info("Belum ada prediksi pada rentang ini. Jalankan `make predict-ml`.")
        else:
            st.plotly_chart(figure)

    st.subheader("Rekonsiliasi beban")
    reconciliation = frames.get("reconciliation", pd.DataFrame())
    diff_mw = mean_reconciliation_diff_mw(reconciliation)
    diff_pct = mean_reconciliation_diff_pct(reconciliation)
    overlap = reconciliation_overlap_hours(reconciliation)
    if diff_mw is not None and diff_pct is not None:
        st.caption(
            "Rata-rata selisih Energy-Charts terhadap ENTSO-E: "
            f"{diff_mw:,.1f} MW ({diff_pct:,.2f} persen) pada {overlap} jam irisan."
        )
    figure = reconciliation_figure(reconciliation, display_timezone)
    if figure is None:
        st.info("Belum ada irisan data batch dan stream pada rentang ini.")
    else:
        st.plotly_chart(figure)

    st.subheader("Prediksi day-ahead 24 jam")
    day_ahead = frames.get("forecast_day_ahead", pd.DataFrame())
    da_error = mean_forecast_error(day_ahead)
    if da_error is not None:
        st.caption(f"Rata-rata galat absolut 24 jam: {da_error:,.1f} MW")
    figure = forecast_figure(
        day_ahead, display_timezone, title="Prediksi day-ahead versus aktual"
    )
    if figure is None:
        st.info("Belum ada prediksi day-ahead. Jalankan `make predict-day-ahead`.")
    else:
        st.plotly_chart(figure)

    st.subheader("Freshness tabel Gold")
    freshness = frames.get("freshness", pd.DataFrame())
    if freshness.empty:
        st.info("Indikator freshness belum tersedia.")
    else:
        st.dataframe(freshness, hide_index=True)

    if errors:
        with st.expander("Sebagian query gagal"):
            for card, message in errors.items():
                st.write(f"`{card}`: {message}")
        if all(card in errors for card in BUSINESS_CARDS):
            st.warning(
                "Tabel Gold tidak dapat dibaca dari Trino. Pastikan `make trino-up` "
                "dan `make publish-gold` sudah dijalankan."
            )
        elif all(frames.get(card, pd.DataFrame()).empty for card in BUSINESS_CARDS):
            st.warning(
                "Tabel Gold belum berisi data. Jalankan `make publish-gold` lalu muat ulang."
            )


def main() -> None:
    st.title("EuroGrid Intelligence")
    st.write(
        "Metrik pasar kelistrikan Eropa dari lapisan Gold. Sumber: Energy-Charts, "
        "ENTSO-E, dan Open-Meteo."
    )

    default = default_filters(latest=latest_gold_date())
    st.sidebar.header("Filter")
    date_range = st.sidebar.date_input(
        "Rentang tanggal",
        value=(default.start, default.end),
    )
    country = st.sidebar.selectbox(
        "Negara",
        COUNTRIES,
        format_func=country_label,
        help="Data Gold tersedia untuk Jerman dan Belanda.",
    )
    bzn = st.sidebar.selectbox(
        "Zona harga",
        ZONES_BY_COUNTRY.get(country, BIDDING_ZONES),
        format_func=zone_label,
        key=f"bzn_{country}",
        help="Zona perdagangan listrik mengikuti negara yang dipilih.",
    )
    display_timezone = st.sidebar.selectbox(
        "Zona waktu grafik",
        TIMEZONES,
        index=2,
        format_func=timezone_label,
        help="Filter tanggal tetap memakai tanggal UTC. Pilihan ini hanya mengubah label waktu di grafik.",
    )
    st.sidebar.caption(
        "Dashboard memuat data Jerman dan Belanda."
    )

    if not isinstance(date_range, tuple) or len(date_range) != 2:
        st.sidebar.warning("Pilih tanggal mulai dan tanggal akhir.")
        return

    try:
        filters = normalize_filters(
            date_range[0].isoformat(),
            date_range[1].isoformat(),
            country=country,
            bzn=bzn,
        )
    except ValueError as exc:
        st.sidebar.error(str(exc))
        return

    render_dashboard(filters, display_timezone)


main()
