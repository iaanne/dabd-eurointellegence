"""Bangun deck progress 30 November 2026, 12 halaman.

Jalankan:
    uv run --with python-pptx python scripts/build_progress_deck.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_deck as bd  # noqa: E402

OUT = ROOT / "docs" / "ppt-progress.pptx"
DASHBOARD = ROOT / "docs" / "evidence" / "images" / "2026-11-29-dashboard-reconciliation-chart.png"


def _style_chart(chart, *, legend: bool, font_size: int = 9) -> None:
    chart.font.name = bd.FONT
    chart.font.size = Pt(font_size)
    chart.has_title = False
    chart.has_legend = legend
    if legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(8)
    chart.value_axis.has_major_gridlines = False
    chart.value_axis.tick_labels.font.size = Pt(7)
    chart.category_axis.tick_labels.font.size = Pt(8)


def add_column_chart(
    slide,
    x,
    y,
    w,
    h,
    categories,
    series,
    colors,
    *,
    number_format: str = "#,##0",
    log_scale: bool = False,
    legend: bool | None = None,
    horizontal: bool = False,
    font_size: int = 9,
):
    data = CategoryChartData()
    data.categories = categories
    for name, values in series.items():
        data.add_series(name, values)

    chart_type = (
        XL_CHART_TYPE.BAR_CLUSTERED if horizontal else XL_CHART_TYPE.COLUMN_CLUSTERED
    )
    chart = slide.shapes.add_chart(chart_type, x, y, w, h, data).chart
    _style_chart(
        chart,
        legend=len(series) > 1 if legend is None else legend,
        font_size=font_size,
    )

    plot = chart.plots[0]
    plot.gap_width = 55
    plot.overlap = -8
    plot.has_data_labels = True
    labels = plot.data_labels
    labels.font.size = Pt(8)
    labels.font.name = bd.FONT
    labels.number_format = number_format
    labels.number_format_is_linked = False
    labels.position = XL_LABEL_POSITION.OUTSIDE_END

    for index, series_obj in enumerate(plot.series):
        series_obj.format.fill.solid()
        series_obj.format.fill.fore_color.rgb = colors[index % len(colors)]
        series_obj.format.line.fill.background()

    if log_scale:
        chart.value_axis.scaling.log_base = 10
    return chart


def add_line_chart(slide, x, y, w, h, categories, values, color, *, number_format: str = "#,##0"):
    data = CategoryChartData()
    data.categories = categories
    data.add_series("Lag", values)
    chart = slide.shapes.add_chart(
        XL_CHART_TYPE.LINE_MARKERS, x, y, w, h, data
    ).chart
    _style_chart(chart, legend=False, font_size=9)
    chart.value_axis.has_major_gridlines = True
    chart.value_axis.major_gridlines.format.line.color.rgb = bd.GRAY_SOFT
    plot = chart.plots[0]
    series = plot.series[0]
    series.format.line.color.rgb = color
    series.format.line.width = Pt(2.25)
    series.smooth = False
    series.marker_size = 6
    plot.has_data_labels = True
    plot.data_labels.font.size = Pt(8)
    plot.data_labels.number_format = number_format
    plot.data_labels.number_format_is_linked = False
    plot.data_labels.position = XL_LABEL_POSITION.ABOVE
    return chart


def add_progress_bar(slide, x, y, w, h, ratio: float, label: str, *, fill=bd.ACCENT):
    bd.add_card(slide, x, y, w, h, bd.GRAY_SOFT)
    inner = bd.add_card(slide, x, y, Inches(w.inches * max(0.02, min(1.0, ratio))), h, fill)
    bd.add_text(slide, x + Inches(0.15), y + Inches(0.08), Inches(2.0), h - Inches(0.1),
                label, 11, True, bd.WHITE if ratio > 0.3 else bd.INK)
    return inner


def title_slide(prs: Presentation) -> None:
    slide = bd.new_slide(prs)
    bd.add_text(slide, Inches(0.75), Inches(0.55), Inches(11.8), Inches(0.3),
                "TBP ADVANCED DATA PLATFORM  ·  KELOMPOK 3", 11, True, bd.MUTED)
    bd.add_text(slide, Inches(0.75), Inches(1.55), Inches(11.8), Inches(1.0),
                "EuroGrid Intelligence", 58, True, bd.INK)
    bd.add_text(slide, Inches(0.75), Inches(2.7), Inches(10.2), Inches(1.0),
                "Dari sumber terbuka ke lakehouse, serving, dan peramalan beban.",
                21, False, bd.MUTED, line_spacing=1.2)
    bd.add_rule(slide, Inches(4.0), Inches(0.75), Inches(4.0), bd.ACCENT)
    bd.add_text(slide, Inches(0.75), Inches(4.35), Inches(7.5), Inches(0.4),
                "Progress Report  ·  30 November 2026", 15, True, bd.INK)
    bd.add_text(slide, Inches(0.75), Inches(4.82), Inches(8.5), Inches(0.4),
                "18 dari 18 requirement selesai  ·  24 service  ·  161 tes", 12, False, bd.MUTED)
    bd.add_text(slide, Inches(9.4), Inches(6.55), Inches(3.15), Inches(0.4),
                "sumber  →  Gold  →  dashboard", 11, True, bd.ACCENT, PP_ALIGN.RIGHT)
    bd.add_notes(slide, "Semua requirement F-01 sampai F-18 selesai. Deck ini merangkum hasil, bukti, dan sisa pekerjaan pengiriman.")


def status_slide(prs: Presentation, number: int) -> None:
    slide = bd.new_slide(prs)
    bd.add_eyebrow(slide, "STATUS")
    bd.add_title(slide, "Semua requirement selesai")
    cards = [
        ("18 / 18", "requirement F-01 sampai F-18"),
        ("24", "service dalam satu compose"),
        ("161", "tes otomatis lulus"),
        ("14", "dataset di katalog"),
    ]
    x = Inches(0.75)
    for value, label in cards:
        bd.add_card(slide, x, Inches(1.65), Inches(2.82), Inches(1.35), bd.ACCENT_SOFT)
        bd.add_text(slide, x + Inches(0.18), Inches(1.78), Inches(2.5), Inches(0.5), value, 28, True, bd.ACCENT)
        bd.add_text(slide, x + Inches(0.18), Inches(2.32), Inches(2.5), Inches(0.55), label, 11, False, bd.MUTED)
        x += Inches(2.98)

    roles = [
        ("Ian", "Platform dan storage", "F-01, F-02, F-07, F-17\n24 service, healthcheck, restore"),
        ("Nad", "Kualitas dan governance", "F-08, F-09, F-14, F-15, F-18\nkatalog, lineage, alert, tes"),
        ("Jim", "Analitik dan ML", "F-03, F-10 SQL, F-11, F-12\nGold, query, MLflow, prediksi"),
        ("El", "Serving, stream, keamanan", "F-04, F-05, F-10 API, F-13, F-16\ndashboard, JWT, sink stream"),
    ]
    x = Inches(0.75)
    for name, role, detail in roles:
        bd.add_card(slide, x, Inches(3.45), Inches(2.82), Inches(2.3), bd.WHITE, bd.LINE)
        bd.add_text(slide, x + Inches(0.18), Inches(3.58), Inches(2.5), Inches(0.3), name, 15, True, bd.INK)
        bd.add_text(slide, x + Inches(0.18), Inches(3.9), Inches(2.5), Inches(0.45), role, 10.5, True, bd.ACCENT)
        bd.add_text(slide, x + Inches(0.18), Inches(4.45), Inches(2.5), Inches(1.1), detail, 9.5, False, bd.MUTED, line_spacing=1.3)
        x += Inches(2.98)
    add_progress_bar(slide, Inches(0.75), Inches(5.98), Inches(11.8), Inches(0.28), 1.0,
                     "18 dari 18 requirement selesai")
    bd.add_footer(slide, number)
    bd.add_notes(slide, "Empat pemilik bidang. Semua requirement selesai dan setiap klaim punya bukti di docs/evidence.")


def architecture_slide(prs: Presentation, number: int) -> None:
    slide = bd.new_slide(prs)
    bd.add_eyebrow(slide, "ARSITEKTUR")
    bd.add_title(slide, "Dua jalur data, satu lakehouse")
    bd.add_text(slide, Inches(0.75), Inches(1.42), Inches(11.8), Inches(0.3),
                "Batch untuk pembangkitan, harga, dan cuaca. Stream untuk beban aktual. Keduanya bertemu di Bronze, Silver, dan Gold.",
                11.5, False, bd.MUTED)

    bd.add_text(slide, Inches(0.75), Inches(2.0), Inches(1.4), Inches(0.25), "BATCH", 9, True, bd.ACCENT)
    batch = ["Energy-Charts\nENTSO-E\nOpen-Meteo", "Prefect\nharian", "Bronze", "Silver", "Gold", "Trino"]
    x = Inches(0.75)
    for index, label in enumerate(batch):
        fill = bd.ACCENT_SOFT if index < 2 else bd.WHITE
        bd.add_box(slide, x, Inches(2.3), Inches(1.55), Inches(0.95), label, fill=fill, line=bd.LINE, title_size=10)
        if index < len(batch) - 1:
            bd.add_arrow(slide, x + Inches(1.58), Inches(2.62), Inches(0.2), Inches(0.28))
        x += Inches(1.78)

    bd.add_text(slide, Inches(0.75), Inches(3.7), Inches(1.4), Inches(0.25), "STREAM", 9, True, bd.AMBER)
    stream = ["ENTSO-E\npolling", "Producer\nRedpanda", "Consumer\nparquet", "Sink\nIceberg", "Bronze/Silver\nstream"]
    x = Inches(0.75)
    for index, label in enumerate(stream):
        fill = bd.AMBER_SOFT if index < 2 else bd.WHITE
        bd.add_box(slide, x, Inches(4.0), Inches(1.85), Inches(0.95), label, fill=fill, line=bd.LINE, title_size=10)
        if index < len(stream) - 1:
            bd.add_arrow(slide, x + Inches(1.88), Inches(4.32), Inches(0.2), Inches(0.28), bd.AMBER)
        x += Inches(2.08)
    bd.add_text(slide, Inches(11.25), Inches(4.12), Inches(1.35), Inches(0.7),
                "Gold\nrekonsiliasi", 9.5, True, bd.AMBER, PP_ALIGN.RIGHT)

    bd.add_card(slide, Inches(0.75), Inches(5.35), Inches(11.8), Inches(1.2), bd.GRAY_SOFT)
    bd.add_text(slide, Inches(0.98), Inches(5.52), Inches(11.35), Inches(0.85),
                "Serving: Trino membaca Iceberg di Garage. Dashboard Streamlit dan API FastAPI membaca Gold. "
                "Prefect menjadwalkan batch dan penerbitan stream tiap jam.",
                12, False, bd.INK, line_spacing=1.3)
    bd.add_footer(slide, number)
    bd.add_notes(slide, "Batch dan stream tidak saling menimpa karena stream memakai tabel sendiri, lalu digabung di Gold dengan filter DE_LU.")


def bronze_silver_slide(prs: Presentation, number: int) -> None:
    slide = bd.new_slide(prs)
    bd.add_eyebrow(slide, "LAKEHOUSE")
    bd.add_title(slide, "Bronze dan Silver")
    bd.add_text(slide, Inches(0.75), Inches(1.48), Inches(7.4), Inches(0.3),
                "Jumlah baris per dataset, Bronze dibanding Silver", 10.5, False, bd.MUTED)
    add_column_chart(
        slide, Inches(0.65), Inches(1.75), Inches(7.6), Inches(3.9),
        ["public_power", "price", "weather", "actual_load", "stream"],
        {
            "Bronze": [54432, 2592, 2592, 2496, 707],
            "Silver": [42336, 2016, 2016, 1920, 707],
        },
        [bd.ACCENT, bd.AMBER],
        number_format="#,##0",
        font_size=8,
    )
    bd.add_card(slide, Inches(8.5), Inches(1.7), Inches(3.85), Inches(3.5), bd.WHITE, bd.LINE)
    bd.add_text(slide, Inches(8.75), Inches(1.9), Inches(3.4), Inches(0.3), "Quality gate", 14, True, bd.INK)
    bd.add_list(
        slide, Inches(8.75), Inches(2.3), Inches(3.35), Inches(2.7),
        [
            "Baris gagal masuk karantina",
            "Laporan mutu per run",
            "Stream: skema event di Bronze",
            "Silver: kolom batch + quality",
            "Hanya DE_LU, berkas rusak dilewati",
        ],
        size=9.5, gap=6,
    )
    bd.add_footer(slide, number)
    bd.add_notes(slide, "Angka snapshot 30 November. Stream 707 event unik dari 3.231 berkas parquet.")


def gold_slide(prs: Presentation, number: int) -> None:
    slide = bd.new_slide(prs)
    bd.add_eyebrow(slide, "GOLD")
    bd.add_title(slide, "Gold siap dianalisis")
    bd.add_text(slide, Inches(0.75), Inches(1.48), Inches(7.0), Inches(0.3),
                "Jumlah baris tabel Gold (skala log)", 10.5, False, bd.MUTED)
    add_column_chart(
        slide, Inches(0.65), Inches(1.75), Inches(7.2), Inches(3.7),
        ["hourly_mix", "daily_price", "forecast", "predictions"],
        {"Baris": [10584, 22, 504, 1008]},
        [bd.ACCENT],
        number_format="#,##0",
        horizontal=True,
        font_size=8,
    )
    bd.add_card(slide, Inches(8.15), Inches(1.7), Inches(4.2), Inches(3.6), bd.ACCENT_SOFT)
    bd.add_text(slide, Inches(8.4), Inches(1.9), Inches(3.7), Inches(0.6), "10 / 10", 30, True, bd.ACCENT)
    bd.add_text(slide, Inches(8.4), Inches(2.45), Inches(3.7), Inches(0.3), "query Trino dijalankan", 11, True, bd.INK)
    bd.add_text(slide, Inches(8.4), Inches(2.85), Inches(3.65), Inches(1.9),
                "14-22 November:\n"
                "4.515 baris bauran\n"
                "215 baris rekonsiliasi\n"
                "4 baris freshness",
                10.5, False, bd.INK, line_spacing=1.35)
    bd.add_text(slide, Inches(0.75), Inches(5.75), Inches(11.8), Inches(0.7),
                "Rekonsiliasi beban: mart_forecast_features menyatukan target Energy-Charts "
                "dengan beban aktual ENTSO-E. Seluruh 215 jam memiliki nilai.",
                10.5, False, bd.MUTED, line_spacing=1.3)
    bd.add_footer(slide, number)
    bd.add_notes(slide, "Bukti 10 query ada di docs/evidence/2026-11-30-gold-10-queries.md.")


def dashboard_slide(prs: Presentation, number: int) -> None:
    slide = bd.new_slide(prs)
    bd.add_eyebrow(slide, "SERVING")
    bd.add_title(slide, "Dashboard Streamlit")
    if DASHBOARD.exists():
        slide.shapes.add_picture(str(DASHBOARD), Inches(0.6), Inches(1.55), width=Inches(7.6))

    kpis = [
        ("198,1", "EUR/MWh", "harga"),
        ("71.562,7", "MW", "beban puncak"),
        ("63,2", "%", "terbarukan"),
        ("689,3", "MW", "galat"),
    ]
    positions = [(8.45, 1.6), (10.35, 1.6), (8.45, 2.3), (10.35, 2.3)]
    for (x, y), (value, unit, label) in zip(positions, kpis):
        bd.add_card(slide, Inches(x), Inches(y), Inches(1.8), Inches(0.62), bd.ACCENT_SOFT)
        bd.add_text(slide, Inches(x + 0.1), Inches(y + 0.05), Inches(1.6), Inches(0.28), value, 13, True, bd.ACCENT)
        bd.add_text(slide, Inches(x + 0.1), Inches(y + 0.32), Inches(1.6), Inches(0.22), unit + " · " + label, 7.5, False, bd.MUTED)

    bd.add_list(
        slide, Inches(8.45), Inches(3.2), Inches(4.2), Inches(2.5),
        [
            ("Lima grafik:", "bauran, terbarukan, harga, prediksi, rekonsiliasi"),
            ("Filter:", "tanggal, negara, zona harga"),
            ("Freshness:", "jumlah baris dan waktu update"),
            ("Refresh:", "otomatis 60 detik"),
        ],
        size=9.5, gap=6,
    )
    bd.add_text(slide, Inches(0.75), Inches(6.6), Inches(11.8), Inches(0.3),
                "Membaca Gold lewat Trino. Bukti: docs/evidence/2026-11-29-dashboard-streamlit.md", 9.5, False, bd.MUTED)
    bd.add_footer(slide, number)
    bd.add_notes(slide, "Tunjukkan grafik rekonsiliasi sebagai bukti data stream sudah masuk Gold.")


def api_slide(prs: Presentation, number: int) -> None:
    slide = bd.new_slide(prs)
    bd.add_eyebrow(slide, "API DAN KEAMANAN")
    bd.add_title(slide, "API FastAPI dengan JWT")
    bd.add_table(
        slide, Inches(0.75), Inches(1.7), Inches(7.3),
        [3.35, 1.6, 2.35],
        [
            ["Endpoint", "Peran", "Isi"],
            ["POST /auth/token", "publik", "token JWT"],
            ["GET /v1/mix/hourly", "semua", "bauran per jam"],
            ["GET /v1/price/daily", "semua", "harga harian"],
            ["GET /v1/predictions", "semua", "prediksi beban"],
            ["GET /v1/admin/audit", "admin", "audit log"],
        ],
        font_size=10.5, row_height=0.45,
    )
    bd.add_card(slide, Inches(8.35), Inches(1.7), Inches(4.0), Inches(2.6), bd.GRAY_SOFT)
    bd.add_text(slide, Inches(8.58), Inches(1.88), Inches(3.55), Inches(0.3), "Kontrol", 14, True, bd.INK)
    bd.add_list(
        slide, Inches(8.58), Inches(2.25), Inches(3.5), Inches(1.9),
        ["JWT HS256, tiga peran", "PBKDF2 untuk kata sandi", "Audit JSONL", "OpenAPI di /docs"],
        size=10, gap=6,
    )
    bd.add_code_card(
        slide, Inches(0.75), Inches(4.7), Inches(11.6), Inches(1.55),
        [
            "TOKEN=$(curl -s -X POST :8000/auth/token -d '{\"username\":\"viewer\",\"password\":\"viewer\"}')",
            "curl :8000/v1/price/daily?start=2026-11-16&end=2026-11-22 -H \"Authorization: Bearer $TOKEN\"",
        ],
        font_size=9,
    )
    bd.add_footer(slide, number)
    bd.add_notes(slide, "Viewer ditolak 403 di endpoint admin. Login gagal dan akses admin tercatat di data/audit/api.jsonl.")


def stream_slide(prs: Presentation, number: int) -> None:
    slide = bd.new_slide(prs)
    bd.add_eyebrow(slide, "STREAMING")
    bd.add_title(slide, "Stream masuk ke lakehouse")
    steps = ["ENTSO-E", "Producer", "Redpanda", "Consumer", "Parquet", "Sink"]
    x = Inches(0.75)
    for index, label in enumerate(steps):
        bd.add_box(slide, x, Inches(1.8), Inches(1.65), Inches(0.8), label, fill=bd.ACCENT_SOFT, line=bd.LINE, title_size=11)
        if index < len(steps) - 1:
            bd.add_arrow(slide, x + Inches(1.68), Inches(2.06), Inches(0.18), Inches(0.25))
        x += Inches(1.95)
    bd.add_list(
        slide, Inches(0.75), Inches(2.95), Inches(5.7), Inches(2.5),
        [
            ("Dedup:", "SQLite per event_id, bertahan setelah restart"),
            ("Watermark:", "15 menit, event terlambat ditandai"),
            ("DLQ:", "event rusak dikirim ke topik DLQ"),
            ("Commit:", "manual setelah parquet selesai"),
            ("Jadwal:", "sink tiap jam lewat Prefect"),
        ],
        size=10.5, gap=7,
    )
    bd.add_text(slide, Inches(6.8), Inches(2.45), Inches(5.5), Inches(0.3),
                "Lag pesan saat uji alert", 11, True, bd.INK)
    add_line_chart(
        slide, Inches(6.7), Inches(2.75), Inches(5.7), Inches(2.35),
        ["15:39", "15:55", "15:56", "15:57"],
        [0, 6000, 0, 0],
        bd.AMBER,
    )
    bd.add_text(slide, Inches(0.75), Inches(5.75), Inches(11.8), Inches(0.3),
                "F-04 dan F-05 selesai. Bukti: docs/evidence/2026-11-29-streaming-event-time.md dan 2026-11-30-stream-batch-bridge.md",
                9.5, False, bd.MUTED)
    bd.add_footer(slide, number)
    bd.add_notes(slide, "Hanya DE_LU yang masuk Gold. NL dan GB tetap tersimpan sebagai parquet.")


def ml_slide(prs: Presentation, number: int) -> None:
    slide = bd.new_slide(prs)
    bd.add_eyebrow(slide, "MACHINE LEARNING")
    bd.add_title(slide, "Dua eksperimen, satu model terbaik")
    bd.add_text(slide, Inches(0.75), Inches(1.48), Inches(7.2), Inches(0.3),
                "MAE dan RMSE pada test set yang sama", 10.5, False, bd.MUTED)
    add_column_chart(
        slide, Inches(0.65), Inches(1.75), Inches(7.6), Inches(3.3),
        ["Ridge", "HistGradientBoosting"],
        {"MAE": [1302.35, 887.39], "RMSE": [1642.63, 1133.38]},
        [bd.ACCENT, bd.AMBER],
        number_format="#,##0.0",
        font_size=8,
    )
    bd.add_card(slide, Inches(8.5), Inches(1.7), Inches(3.85), Inches(3.35), bd.ACCENT_SOFT)
    bd.add_text(slide, Inches(8.75), Inches(1.9), Inches(3.4), Inches(0.3), "Model terbaik", 11, True, bd.MUTED)
    bd.add_text(slide, Inches(8.75), Inches(2.2), Inches(3.4), Inches(0.7), "HistGradient\nBoosting", 18, True, bd.ACCENT, line_spacing=1.1)
    bd.add_text(slide, Inches(8.75), Inches(3.0), Inches(3.35), Inches(1.8),
                "MAE 887,39\nRMSE 1.133,38\nMAPE 1,62%\nR2 0,980\n403 latih / 101 uji",
                10.5, False, bd.INK, line_spacing=1.35)
    bd.add_list(
        slide, Inches(0.75), Inches(5.3), Inches(11.8), Inches(1.4),
        [
            ("MLflow:", "dua run FINISHED, parameter, metrik, versi dataset dan kode"),
            ("Artefak:", "model.pkl, metadata.json, latest_report.json di data/models"),
            ("Prediksi:", "1.008 baris; 24 baris malformed ditandai, bukan dipaksa"),
        ],
        size=10, gap=5,
    )
    bd.add_footer(slide, number)
    bd.add_notes(slide, "Bukti F-03, F-11, F-12 ada di docs/evidence/2026-11-30-ml-and-backfill.md.")


def observability_slide(prs: Presentation, number: int) -> None:
    slide = bd.new_slide(prs)
    bd.add_eyebrow(slide, "OBSERVABILITY")
    bd.add_title(slide, "Metrik, log, lineage, dan alert")
    bd.add_table(
        slide, Inches(0.75), Inches(1.7), Inches(8.6),
        [2.6, 2.8, 3.2],
        [
            ["Sinyal", "Alat", "Cakupan"],
            ["Metrik", "Prometheus + Grafana", "tabel, flow, host, Redpanda"],
            ["Log", "JSON satu baris", "timestamp, severity, service, run_id"],
            ["Lineage", "Marquez", "source -> Bronze -> Silver -> Gold"],
            ["Alert", "Alertmanager + sink", "6 aturan, webhook lokal"],
        ],
        font_size=10.5, row_height=0.5,
    )
    bd.add_card(slide, Inches(9.7), Inches(1.7), Inches(2.65), Inches(2.45), bd.AMBER_SOFT)
    bd.add_text(slide, Inches(9.9), Inches(1.9), Inches(2.25), Inches(2.0),
                "6\nATURAN\nALERT", 17, True, bd.AMBER, PP_ALIGN.CENTER, line_spacing=1.35)
    bd.add_text(slide, Inches(0.75), Inches(4.55), Inches(11.8), Inches(0.3),
                "Status alert", 13, True, bd.INK)
    alerts = [
        ("Flow gagal", "terbukti", True),
        ("Lag stream", "terbukti", True),
        ("Exporter down", "terbukti", True),
        ("CPU tinggi", "terbukti", True),
        ("Memori rendah", "aktif", False),
        ("Data stale", "aktif", False),
    ]
    positions = [(0.75, 4.95), (4.55, 4.95), (8.35, 4.95), (0.75, 5.5), (4.55, 5.5), (8.35, 5.5)]
    for (x, y), (name, status, proven) in zip(positions, alerts):
        fill = bd.ACCENT_SOFT if proven else bd.AMBER_SOFT
        color = bd.ACCENT if proven else bd.AMBER
        bd.add_card(slide, Inches(x), Inches(y), Inches(3.55), Inches(0.42), fill)
        bd.add_text(slide, Inches(x + 0.12), Inches(y + 0.08), Inches(2.3), Inches(0.25), name, 9.5, True, bd.INK)
        bd.add_text(slide, Inches(x + 2.55), Inches(y + 0.08), Inches(0.9), Inches(0.25), status, 8.5, True, color, PP_ALIGN.RIGHT)
    bd.add_text(slide, Inches(0.75), Inches(6.15), Inches(11.8), Inches(0.3),
                "Tiga tipe wajib sudah firing dan resolved. Dua alert resource menunggu kondisi nyata.",
                9.5, False, bd.MUTED)
    bd.add_footer(slide, number)
    bd.add_notes(slide, "Tiga tipe alert wajib sudah punya bukti. Dua alert resource tambahan juga aktif.")


def backup_slide(prs: Presentation, number: int) -> None:
    slide = bd.new_slide(prs)
    bd.add_eyebrow(slide, "RECOVERY")
    bd.add_title(slide, "Backup dan restore terukur")
    cards = [
        ("88 detik", "RTO sampai Trino siap"),
        ("0 detik", "RPO pada snapshot uji"),
        ("73 detik", "durasi backup"),
        ("4.095", "berkas dibandingkan"),
    ]
    x = Inches(0.75)
    for value, label in cards:
        bd.add_card(slide, x, Inches(1.55), Inches(2.82), Inches(1.2), bd.ACCENT_SOFT)
        bd.add_text(slide, x + Inches(0.18), Inches(1.66), Inches(2.5), Inches(0.45), value, 24, True, bd.ACCENT)
        bd.add_text(slide, x + Inches(0.18), Inches(2.15), Inches(2.5), Inches(0.45), label, 9.5, False, bd.MUTED)
        x += Inches(2.98)

    timeline = [
        ("Backup", "73 detik", 0.75),
        ("Restore", "88 detik", 4.55),
        ("Verifikasi", "Gold identik", 8.35),
    ]
    for label, detail, x in timeline:
        bd.add_box(slide, Inches(x), Inches(3.15), Inches(3.55), Inches(0.7),
                   f"{label}  ·  {detail}", fill=bd.WHITE, line=bd.LINE, title_size=10.5)
    bd.add_arrow(slide, Inches(4.33), Inches(3.37), Inches(0.18), Inches(0.25))
    bd.add_arrow(slide, Inches(8.13), Inches(3.37), Inches(0.18), Inches(0.25))

    bd.add_list(
        slide, Inches(0.75), Inches(4.15), Inches(11.8), Inches(2.2),
        [
            ("Cakupan:", "Postgres iceberg, mlflow, metabase; volume Garage, artefak MLflow, state Prefect"),
            ("Rehearsal:", "checksum tabel, 4.095 berkas, integrity SQLite Garage dan Prefect"),
            ("Restore destruktif:", "volume dikosongkan, isi dipulihkan, publish-gold tidak menggandakan"),
            ("Belum tercakup:", "Redpanda, alert, Prometheus, Grafana, dan Marquez"),
        ],
        size=9.8, gap=6,
    )
    bd.add_text(slide, Inches(0.75), Inches(6.45), Inches(11.8), Inches(0.3),
                "Bukti: docs/evidence/2026-11-29-restore-rto-rpo.md", 9.5, False, bd.MUTED)
    bd.add_footer(slide, number)
    bd.add_notes(slide, "Restore dilakukan pada project yang sama. Target RTO di arsitektur 30 menit, hasil uji 88 detik.")


def closing_slide(prs: Presentation, number: int) -> None:
    slide = bd.new_slide(prs)
    bd.add_eyebrow(slide, "PENUTUP")
    bd.add_title(slide, "Selesai, dengan batas yang jelas")
    add_progress_bar(slide, Inches(0.75), Inches(1.55), Inches(6.2), Inches(0.28), 1.0,
                     "18 dari 18 requirement selesai")
    bd.add_list(
        slide, Inches(0.75), Inches(2.1), Inches(6.4), Inches(3.4),
        [
            ("18/18 requirement", "punya kode, tes, dan bukti"),
            ("161 tes", "lulus di lokal dan clone bersih"),
            ("24 service", "23 punya healthcheck"),
            ("Satu jalur", "batch dan stream bertemu di Gold"),
        ],
        size=12, gap=11,
    )
    bd.add_card(slide, Inches(7.4), Inches(1.7), Inches(4.95), Inches(3.8), bd.AMBER_SOFT)
    bd.add_text(slide, Inches(7.65), Inches(1.9), Inches(4.45), Inches(0.35), "Sisa pekerjaan", 15, True, bd.AMBER)
    bd.add_list(
        slide, Inches(7.65), Inches(2.35), Inches(4.4), Inches(2.9),
        [
            "Rekam video demo",
            "Segarkan data sebelum presentasi",
            "Hapus branch feat/lokal-30nov setelah aman",
        ],
        size=11, gap=8,
    )
    bd.add_text(slide, Inches(0.75), Inches(5.75), Inches(11.8), Inches(0.8),
                "Batas: stream hanya DE_LU, artefak model di data/models, API belum punya rate limit, "
                "backup belum mencakup Redpanda dan monitoring.",
                10.5, False, bd.MUTED, line_spacing=1.3)
    bd.add_footer(slide, number)
    bd.add_notes(slide, "Tutup dengan tiga batas utama dan dua pekerjaan pengiriman yang tersisa.")


def build() -> Path:
    prs = Presentation()
    prs.slide_width = bd.SW
    prs.slide_height = bd.SH

    title_slide(prs)
    status_slide(prs, 2)
    architecture_slide(prs, 3)
    bronze_silver_slide(prs, 4)
    gold_slide(prs, 5)
    dashboard_slide(prs, 6)
    api_slide(prs, 7)
    stream_slide(prs, 8)
    ml_slide(prs, 9)
    observability_slide(prs, 10)
    backup_slide(prs, 11)
    closing_slide(prs, 12)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    return OUT


if __name__ == "__main__":
    print(build())
